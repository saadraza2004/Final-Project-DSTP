from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List

from langchain_core.messages import AIMessage, HumanMessage

from app.core.database import get_db_connection
from app.models.schemas import ThreadMessageSchema, ThreadSummarySchema


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_thread(thread_id: str | None, first_message: str) -> str:
    """Return an existing thread_id or create a new thread record."""
    tid = (thread_id or "").strip() or f"thread-{uuid.uuid4().hex[:10]}"
    now = _now_iso()
    title = (first_message.strip()[:52] + "...") if len(first_message.strip()) > 52 else first_message.strip()
    if not title:
        title = "New Conversation"

    with get_db_connection() as conn:
        existing = conn.execute(
            "SELECT thread_id FROM threads WHERE thread_id = ?",
            (tid,),
        ).fetchone()
        if not existing:
            conn.execute(
                """
                INSERT INTO threads (thread_id, title, created_at, updated_at, last_agent, turn_count)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (tid, title, now, now, "supervisor"),
            )
    return tid


def touch_thread(thread_id: str, agents_used: List[str]) -> None:
    now = _now_iso()
    last_agent = agents_used[-1] if agents_used else "supervisor"
    with get_db_connection() as conn:
        conn.execute(
            """
            UPDATE threads
            SET updated_at = ?, last_agent = ?, turn_count = turn_count + 1
            WHERE thread_id = ?
            """,
            (now, last_agent, thread_id),
        )


def list_threads() -> List[ThreadSummarySchema]:
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT thread_id, title, created_at, updated_at, last_agent, turn_count FROM threads ORDER BY updated_at DESC"
        ).fetchall()
    return [ThreadSummarySchema(**dict(r)) for r in rows]


def get_thread(thread_id: str) -> ThreadSummarySchema | None:
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT thread_id, title, created_at, updated_at, last_agent, turn_count FROM threads WHERE thread_id = ?",
            (thread_id,),
        ).fetchone()
    return ThreadSummarySchema(**dict(row)) if row else None


def delete_thread(thread_id: str) -> bool:
    with get_db_connection() as conn:
        cur = conn.execute("DELETE FROM threads WHERE thread_id = ?", (thread_id,))
    return cur.rowcount > 0


async def get_thread_messages(graph, thread_id: str) -> List[ThreadMessageSchema]:
    """Read user-facing messages persisted in the LangGraph Checkpointer for a thread."""
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = await graph.aget_state(config)
    if not snapshot or not snapshot.values:
        return []

    raw_messages = snapshot.values.get("messages", [])
    result: List[ThreadMessageSchema] = []
    for msg in raw_messages:
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        if isinstance(msg, HumanMessage):
            result.append(ThreadMessageSchema(role="user", content=content))
        elif isinstance(msg, AIMessage):
            name = getattr(msg, "name", None)
            # Only surface the final supervisor synthesis messages in chat bubbles
            if name in ("order_ops_agent", "policy_rag_agent", "analytics_agent"):
                continue
            result.append(ThreadMessageSchema(role="assistant", content=content, agent=name or "supervisor"))
    return result
