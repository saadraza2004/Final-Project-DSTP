from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agents.state import SupervisorDecision
from app.core.config import get_settings
from app.main import create_app


class _FakeStructuredSupervisor:
    """Simulates multi-hop Supervisor decisions without external API calls."""

    def __init__(self, state_counter: dict[str, int]):
        self.counter = state_counter

    async def ainvoke(self, messages) -> SupervisorDecision:
        step = self.counter["sup"]
        self.counter["sup"] += 1
        # Turn 1: route policy_rag_agent -> order_ops_agent -> FINISH
        if step == 0:
            return SupervisorDecision(
                next_agent="policy_rag_agent",
                reasoning="Check return policy first before processing order refund.",
                task_instruction="Check standard return window eligibility rules.",
            )
        if step == 1:
            return SupervisorDecision(
                next_agent="order_ops_agent",
                reasoning="Policy retrieved; now verify ORD-1002 order details.",
                task_instruction="Look up order ORD-1002.",
            )
        return SupervisorDecision(
            next_agent="FINISH",
            reasoning="Both policy and order facts gathered.",
            task_instruction="",
        )


class _FakeChatModel:
    """Deterministic fake LLM supporting with_structured_output, bind_tools, and ainvoke."""

    def __init__(self, role: str, counter: dict[str, int]):
        self.role = role
        self.counter = counter
        self._bound_tools: list[str] = []

    def with_structured_output(self, schema):
        return _FakeStructuredSupervisor(self.counter)

    def bind_tools(self, tools):
        clone = _FakeChatModel(self.role, self.counter)
        clone._bound_tools = [t.name for t in tools]
        return clone

    async def ainvoke(self, messages) -> AIMessage:
        if self._bound_tools:
            # Call the first relevant tool once, then summarize after ToolMessage arrives
            has_tool_msg = any(m.__class__.__name__ == "ToolMessage" for m in messages)
            if not has_tool_msg:
                if "search_store_policies" in self._bound_tools:
                    return AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "id": "tc_pol_1",
                                "name": "search_store_policies",
                                "args": {"query": "return window", "category": "returns"},
                            }
                        ],
                    )
                if "lookup_order" in self._bound_tools:
                    return AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "id": "tc_ord_1",
                                "name": "lookup_order",
                                "args": {"order_id": "ORD-1002"},
                            }
                        ],
                    )
            return AIMessage(content="Tool verification complete: ORD-1002 is delivered and eligible under POL-RETURNS-01.")

        return AIMessage(
            content=(
                "Based on **POL-RETURNS-01** (30-day standard return window) and order lookup for "
                "**ORD-1002** (delivered 14 days ago), the order is eligible for a full refund."
            )
        )


@pytest.fixture
def test_client(monkeypatch):
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "api_test.db"
        monkeypatch.setenv("DATABASE_PATH", str(db_file))
        monkeypatch.setenv("GROQ_API_KEY", "test-key")
        get_settings.cache_clear()

        counter = {"sup": 0}

        def fake_factory(role: str = "agent"):
            return _FakeChatModel(role, counter)

        app = create_app(
            checkpointer_override=MemorySaver(),
            llm_factory_override=fake_factory,
        )
        with TestClient(app) as client:
            yield client, counter
        get_settings.cache_clear()


def test_health_and_dashboard(test_client):
    client, _ = test_client
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "order_ops_agent" in health.json()["agents"]

    dash = client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    assert len(dash.json()["orders"]) == 12
    assert len(dash.json()["products"]) == 7


def test_multi_agent_chat_and_thread_memory(test_client):
    client, counter = test_client

    resp = client.post(
        "/api/chat",
        json={"message": "Check if ORD-1002 is eligible for a refund under our policy."},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["thread_id"].startswith("thread-")
    assert body["agents_used"] == ["policy_rag_agent", "order_ops_agent"]
    assert len(body["routing_trace"]) == 3
    assert len(body["tool_events"]) == 2
    assert "POL-RETURNS-01" in body["reply"]

    # Verify thread persistence & history endpoint
    tid = body["thread_id"]
    hist = client.get(f"/api/threads/{tid}")
    assert hist.status_code == 200
    msgs = hist.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"

    # Second turn on same thread (counter triggers direct FINISH)
    resp2 = client.post(
        "/api/chat",
        json={"thread_id": tid, "message": "Thanks!"},
    )
    assert resp2.status_code == 200
    hist2 = client.get(f"/api/threads/{tid}")
    assert len(hist2.json()["messages"]) == 4


def test_sse_streaming_endpoint(test_client):
    client, _ = test_client
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"message": "Check ORD-1002 refund policy eligibility"},
    ) as stream_resp:
        assert stream_resp.status_code == 200
        events: list[dict[str, Any]] = []
        for line in stream_resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))

    event_types = [e["type"] for e in events]
    assert "thread_init" in event_types
    assert "supervisor_decision" in event_types
    assert "agent_start" in event_types
    assert "tool_call" in event_types
    assert "tool_result" in event_types
    assert "final_response" in event_types
    assert "done" in event_types
