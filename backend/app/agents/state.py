from __future__ import annotations

from typing import Annotated, Any, Literal, Sequence, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

AgentName = Literal["order_ops_agent", "policy_rag_agent", "analytics_agent"]
RouteTarget = Literal["order_ops_agent", "policy_rag_agent", "analytics_agent", "FINISH"]


def _resettable_list(
    existing: list[dict[str, Any]] | None,
    update: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Append items per turn, or reset when sentinel {'__reset__': True} is passed."""
    if update is None:
        return list(existing or [])
    if len(update) == 1 and update[0].get("__reset__") is True:
        return []
    return list(existing or []) + list(update)


def _resettable_str_list(
    existing: list[str] | None,
    update: list[str] | None,
) -> list[str]:
    """Append unique agent names per turn, or reset on '__RESET__' sentinel."""
    if update is None:
        return list(existing or [])
    if update == ["__RESET__"]:
        return []
    merged = list(existing or [])
    for item in update:
        if item not in merged:
            merged.append(item)
    return merged


class SupervisorDecision(BaseModel):
    """Structured routing decision produced by the central Supervisor Agent."""

    next_agent: RouteTarget = Field(
        description=(
            "Which specialized sub-agent should execute next, or 'FINISH' if enough "
            "information has been gathered to answer the user completely."
        )
    )
    reasoning: str = Field(
        description="Brief rationale explaining why this agent or FINISH was selected."
    )
    task_instruction: str = Field(
        default="",
        description="Focused sub-task instruction for the selected sub-agent, or empty if FINISH.",
    )


class AgentState(TypedDict):
    """Shared LangGraph state persisted via Checkpointer across conversation turns."""

    messages: Annotated[Sequence[BaseMessage], add_messages]
    next_agent: str
    task_instruction: str
    routing_trace: Annotated[list[dict[str, Any]], _resettable_list]
    tool_events: Annotated[list[dict[str, Any]], _resettable_list]
    agents_invoked: Annotated[list[str], _resettable_str_list]
    step_count: int
    final_response: str | None
    error: str | None
