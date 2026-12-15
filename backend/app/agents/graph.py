from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Callable, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_groq import ChatGroq
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from app.agents.state import AgentState, SupervisorDecision
from app.agents.tools import ANALYTICS_TOOLS, ORDER_OPS_TOOLS, POLICY_RAG_TOOLS
from app.core.config import get_settings

AGENT_METADATA: dict[str, dict[str, str]] = {
    "supervisor": {
        "label": "Supervisor Agent",
        "role": "Central Orchestrator & Synthesizer",
    },
    "order_ops_agent": {
        "label": "Order Ops Agent",
        "role": "SQLite Order, Inventory & Refund Actions",
    },
    "policy_rag_agent": {
        "label": "Policy RAG Agent",
        "role": "Store Policy & Warranty Knowledge Retrieval",
    },
    "analytics_agent": {
        "label": "Analytics Agent",
        "role": "Sales, Refund Rate & Stock Health Insights",
    },
}

SUPERVISOR_SYSTEM_PROMPT = """You are the central Supervisor Agent for OpsPulse AI, an E-Commerce Operations & Customer Support multi-agent system.

You orchestrate three specialized sub-agents:
1. `order_ops_agent`: Database & API Action Agent. Use for looking up specific orders (e.g., ORD-1001), listing a customer's orders, checking live product inventory/stock, updating shipping addresses (if status is 'processing'), or executing refunds in the database.
2. `policy_rag_agent`: Store Policy & Warranty RAG Agent. Use for retrieving official store rules on returns, 30/45-day eligibility windows, final-sale clearance exceptions, shipping address change rules, hardware warranties, customer tiers (standard/plus/vip), and low-stock thresholds.
3. `analytics_agent`: Operations & Data Analysis Agent. Use for aggregate metrics: sales revenue, refund rates, order status breakdowns, refund reason analysis, and inventory health audits.

ROUTING RULES:
- For compound queries (e.g. "Check if ORD-1002 is eligible for a refund under our policy and process it"), route sequentially: first gather policy rules (`policy_rag_agent`) and/or order details (`order_ops_agent`), then execute actions if eligible, then choose `FINISH`.
- Do NOT call the same sub-agent repeatedly with the exact same request if it already answered that part.
- Once all required facts and actions are complete (or for simple greetings / capability questions), select `FINISH`.
- Always provide a clear `reasoning` and a specific `task_instruction` when routing to a sub-agent.
"""

SYNTHESIS_SYSTEM_PROMPT = """You are the Supervisor Agent for OpsPulse AI.
Synthesize the findings from the sub-agent reports in the conversation into a clear, accurate, well-structured final response for the user.
- Cite exact order IDs, ticket IDs, policy document IDs (e.g. POL-RETURNS-01), numbers, and statuses returned by the sub-agents.
- Never invent data that did not come from the sub-agent reports.
- Keep formatting clean with concise bullet points or markdown tables where helpful.
"""

SUBAGENT_PROMPTS: dict[str, str] = {
    "order_ops_agent": (
        "You are the Order Ops Agent (Database/API Action Agent). "
        "Use your tools to inspect orders, customers, inventory, update shipping addresses, or process refunds. "
        "Always check order details via `lookup_order` before modifying an order or processing a refund. "
        "Report exact JSON facts, IDs, amounts, and any validation errors clearly."
    ),
    "policy_rag_agent": (
        "You are the Policy RAG Agent (Knowledge Retrieval Agent). "
        "Use `search_store_policies` and `list_policy_topics` to retrieve official store rules. "
        "Always cite exact policy doc_ids (e.g., POL-RETURNS-01, POL-SHIPPING-01) and key conditions."
    ),
    "analytics_agent": (
        "You are the Analytics Agent (Data Analysis Agent). "
        "Use your analytics tools to compute sales metrics, refund rates, refund reason breakdowns, and inventory health audits. "
        "Present exact figures, percentages, and actionable operational highlights."
    ),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _emit_stream_event(event: dict[str, Any]) -> None:
    """Safely emit a custom LangGraph stream event if running under stream_mode='custom'."""
    try:
        writer = get_stream_writer()
        if writer is not None:
            writer(event)
    except Exception:
        # Safe no-op when invoked synchronously outside streaming runtime
        pass


def _default_llm_factory(role: str = "agent") -> BaseChatModel:
    settings = get_settings()
    if not settings.groq_api_key.strip():
        raise RuntimeError(
            "GROQ_API_KEY is not configured. Add it to your .env file before sending queries."
        )
    model_name = (
        settings.groq_supervisor_model if role == "supervisor" else settings.groq_agent_model
    )
    return ChatGroq(
        model=model_name,
        temperature=0.0,
        api_key=settings.groq_api_key,
        max_retries=2,
    )


def _clean_history_for_llm(messages: Sequence[BaseMessage]) -> list[BaseMessage]:
    """Normalize conversation messages into alternating Human/AI turns safe for Groq APIs."""
    cleaned: list[BaseMessage] = []
    for msg in messages:
        content = msg.content if isinstance(msg.content, str) else json.dumps(msg.content)
        if not content.strip():
            continue
        if isinstance(msg, HumanMessage):
            if cleaned and isinstance(cleaned[-1], HumanMessage):
                cleaned[-1] = HumanMessage(content=f"{cleaned[-1].content}\n\n{content}")
            else:
                cleaned.append(HumanMessage(content=content))
        elif isinstance(msg, AIMessage):
            if cleaned and isinstance(cleaned[-1], AIMessage):
                cleaned[-1] = AIMessage(content=f"{cleaned[-1].content}\n\n{content}")
            else:
                cleaned.append(AIMessage(content=content))
    return cleaned


def _parse_decision_fallback(text: str) -> SupervisorDecision:
    """Parse JSON routing decision if structured output fails."""
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            data = json.loads(match.group(0))
            return SupervisorDecision.model_validate(data)
        except Exception:
            pass
    lower = text.lower()
    for target in ("order_ops_agent", "policy_rag_agent", "analytics_agent"):
        if target in lower:
            return SupervisorDecision(
                next_agent=target,
                reasoning="Fallback text routing match.",
                task_instruction=text[:300],
            )
    return SupervisorDecision(
        next_agent="FINISH",
        reasoning="Defaulting to FINISH after response synthesis.",
        task_instruction="",
    )


def _format_error(exc: Exception) -> str:
    msg = str(exc)
    lower = msg.lower()
    if "invalid_api_key" in lower or "401" in lower or "authentication" in lower:
        return (
            "Groq API authentication failed (401 Invalid API Key). "
            "Please verify GROQ_API_KEY in your .env file and restart the backend."
        )
    if "rate_limit" in lower or "429" in lower:
        return "Groq API rate limit reached (429). Please wait a few seconds and retry."
    return f"Agent execution error: {msg}"


def _prepare_turn_node(state: AgentState) -> dict[str, Any]:
    """Reset per-turn routing/tool trace lists while preserving persistent message memory."""
    return {
        "step_count": 0,
        "next_agent": "",
        "task_instruction": "",
        "routing_trace": [{"__reset__": True}],
        "tool_events": [{"__reset__": True}],
        "agents_invoked": ["__RESET__"],
        "final_response": None,
        "error": None,
    }


def _make_supervisor_node(llm_factory: Callable[[str], BaseChatModel]):
    async def supervisor_node(state: AgentState) -> dict[str, Any]:
        settings = get_settings()
        step_count = state.get("step_count", 0)
        history = _clean_history_for_llm(state.get("messages", []))

        # Guard against infinite routing loops
        if step_count >= settings.max_graph_steps:
            decision = SupervisorDecision(
                next_agent="FINISH",
                reasoning=f"Reached maximum orchestration steps ({settings.max_graph_steps}); synthesizing available findings.",
                task_instruction="",
            )
        else:
            try:
                llm = llm_factory("supervisor")
                structured_llm = llm.with_structured_output(SupervisorDecision)
                prompt_messages = [
                    SystemMessage(content=SUPERVISOR_SYSTEM_PROMPT),
                    *history,
                    HumanMessage(
                        content=(
                            f"Current orchestration step: {step_count + 1}/{settings.max_graph_steps}. "
                            f"Agents already called this turn: {state.get('agents_invoked', [])}. "
                            "Decide the next_agent ('order_ops_agent', 'policy_rag_agent', 'analytics_agent', or 'FINISH')."
                        )
                    ),
                ]
                raw_decision = await structured_llm.ainvoke(prompt_messages)
                if isinstance(raw_decision, SupervisorDecision):
                    decision = raw_decision
                elif isinstance(raw_decision, dict):
                    decision = SupervisorDecision.model_validate(raw_decision)
                else:
                    decision = _parse_decision_fallback(str(raw_decision))
            except Exception as exc:
                err_msg = _format_error(exc)
                _emit_stream_event({"type": "error", "agent": "supervisor", "message": err_msg, "timestamp": _now_iso()})
                return {
                    "next_agent": "FINISH",
                    "error": err_msg,
                    "final_response": err_msg,
                    "messages": [AIMessage(content=err_msg, name="supervisor")],
                }

        trace_entry = {
            "step": step_count + 1,
            "from_agent": "supervisor",
            "to_agent": decision.next_agent,
            "reasoning": decision.reasoning,
            "instruction": decision.task_instruction,
            "timestamp": _now_iso(),
        }
        _emit_stream_event(
            {
                "type": "supervisor_decision",
                "step": step_count + 1,
                "next_agent": decision.next_agent,
                "reasoning": decision.reasoning,
                "instruction": decision.task_instruction,
                "timestamp": trace_entry["timestamp"],
            }
        )

        if decision.next_agent == "FINISH":
            try:
                llm = llm_factory("supervisor")
                synth_messages = [SystemMessage(content=SYNTHESIS_SYSTEM_PROMPT), *history]
                final_msg = await llm.ainvoke(synth_messages)
                final_text = (
                    final_msg.content
                    if isinstance(final_msg.content, str)
                    else json.dumps(final_msg.content)
                )
            except Exception as exc:
                err_msg = _format_error(exc)
                _emit_stream_event({"type": "error", "agent": "supervisor", "message": err_msg, "timestamp": _now_iso()})
                return {
                    "next_agent": "FINISH",
                    "routing_trace": [trace_entry],
                    "step_count": step_count + 1,
                    "error": err_msg,
                    "final_response": err_msg,
                    "messages": [AIMessage(content=err_msg, name="supervisor")],
                }

            return {
                "next_agent": "FINISH",
                "task_instruction": "",
                "routing_trace": [trace_entry],
                "step_count": step_count + 1,
                "final_response": final_text,
                "messages": [AIMessage(content=final_text, name="supervisor")],
            }

        return {
            "next_agent": decision.next_agent,
            "task_instruction": decision.task_instruction,
            "routing_trace": [trace_entry],
            "step_count": step_count + 1,
        }

    return supervisor_node


def _make_subagent_node(
    agent_name: str,
    tools: Sequence[BaseTool],
    llm_factory: Callable[[str], BaseChatModel],
):
    tool_map = {t.name: t for t in tools}
    system_prompt = SUBAGENT_PROMPTS[agent_name]

    async def subagent_node(state: AgentState) -> dict[str, Any]:
        started_at = _now_iso()
        instruction = state.get("task_instruction", "").strip()
        history = _clean_history_for_llm(state.get("messages", []))

        _emit_stream_event(
            {
                "type": "agent_start",
                "agent": agent_name,
                "label": AGENT_METADATA[agent_name]["label"],
                "instruction": instruction,
                "timestamp": started_at,
            }
        )

        local_messages: list[BaseMessage] = [
            SystemMessage(content=system_prompt),
            *history[-6:],
        ]
        if instruction:
            local_messages.append(
                HumanMessage(content=f"Supervisor assigned sub-task: {instruction}")
            )

        collected_tools: list[dict[str, Any]] = []
        summary_text = ""

        try:
            llm = llm_factory("agent").bind_tools(list(tools))
            for _ in range(4):
                ai_reply = await llm.ainvoke(local_messages)
                local_messages.append(ai_reply)

                tool_calls = getattr(ai_reply, "tool_calls", None) or []
                if not tool_calls:
                    summary_text = (
                        ai_reply.content
                        if isinstance(ai_reply.content, str)
                        else json.dumps(ai_reply.content)
                    )
                    break

                for tc in tool_calls:
                    tc_name = tc.get("name", "")
                    tc_args = tc.get("args", {})
                    tc_id = tc.get("id") or f"call_{len(collected_tools) + 1}"

                    _emit_stream_event(
                        {
                            "type": "tool_call",
                            "agent": agent_name,
                            "tool_name": tc_name,
                            "tool_args": tc_args,
                            "timestamp": _now_iso(),
                        }
                    )

                    tool_fn = tool_map.get(tc_name)
                    if tool_fn is None:
                        tool_output = json.dumps({"error": f"Unknown tool '{tc_name}'"})
                        status = "error"
                    else:
                        try:
                            raw_out = await tool_fn.ainvoke(tc_args)
                            tool_output = raw_out if isinstance(raw_out, str) else json.dumps(raw_out)
                            status = "success"
                        except Exception as tool_exc:
                            tool_output = json.dumps({"error": str(tool_exc)})
                            status = "error"

                    tool_event = {
                        "agent": agent_name,
                        "tool_name": tc_name,
                        "tool_args": tc_args,
                        "tool_output": tool_output,
                        "status": status,
                        "timestamp": _now_iso(),
                    }
                    collected_tools.append(tool_event)
                    _emit_stream_event({"type": "tool_result", **tool_event})
                    local_messages.append(
                        ToolMessage(content=tool_output, tool_call_id=tc_id)
                    )
            else:
                # Reached internal max tool rounds; ask model to summarize without tools
                final_sub = await llm_factory("agent").ainvoke(
                    local_messages
                    + [HumanMessage(content="Summarize your tool findings concisely for the Supervisor.")]
                )
                summary_text = (
                    final_sub.content
                    if isinstance(final_sub.content, str)
                    else json.dumps(final_sub.content)
                )
        except Exception as exc:
            err_msg = _format_error(exc)
            _emit_stream_event(
                {
                    "type": "error",
                    "agent": agent_name,
                    "message": err_msg,
                    "timestamp": _now_iso(),
                }
            )
            summary_text = f"[{AGENT_METADATA[agent_name]['label']} Error]: {err_msg}"
            return {
                "messages": [AIMessage(content=summary_text, name=agent_name)],
                "tool_events": collected_tools,
                "agents_invoked": [agent_name],
                "error": err_msg,
            }

        report = f"[{AGENT_METADATA[agent_name]['label']} Report]\n{summary_text}"
        _emit_stream_event(
            {
                "type": "agent_end",
                "agent": agent_name,
                "label": AGENT_METADATA[agent_name]["label"],
                "summary": summary_text[:500],
                "timestamp": _now_iso(),
            }
        )

        return {
            "messages": [AIMessage(content=report, name=agent_name)],
            "tool_events": collected_tools,
            "agents_invoked": [agent_name],
        }

    return subagent_node


def _route_from_supervisor(state: AgentState) -> str:
    if state.get("error"):
        return END
    target = state.get("next_agent", "FINISH")
    if target in ("order_ops_agent", "policy_rag_agent", "analytics_agent"):
        return target
    return END


def build_multi_agent_graph(
    checkpointer: BaseCheckpointSaver | None = None,
    llm_factory: Callable[[str], BaseChatModel] | None = None,
):
    """Build and compile the LangGraph Supervisor-Subagent state graph."""
    factory = llm_factory or _default_llm_factory

    builder = StateGraph(AgentState)
    builder.add_node("prepare_turn", _prepare_turn_node)
    builder.add_node("supervisor", _make_supervisor_node(factory))
    builder.add_node("order_ops_agent", _make_subagent_node("order_ops_agent", ORDER_OPS_TOOLS, factory))
    builder.add_node("policy_rag_agent", _make_subagent_node("policy_rag_agent", POLICY_RAG_TOOLS, factory))
    builder.add_node("analytics_agent", _make_subagent_node("analytics_agent", ANALYTICS_TOOLS, factory))

    builder.add_edge(START, "prepare_turn")
    builder.add_edge("prepare_turn", "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {
            "order_ops_agent": "order_ops_agent",
            "policy_rag_agent": "policy_rag_agent",
            "analytics_agent": "analytics_agent",
            END: END,
        },
    )
    builder.add_edge("order_ops_agent", "supervisor")
    builder.add_edge("policy_rag_agent", "supervisor")
    builder.add_edge("analytics_agent", "supervisor")

    return builder.compile(checkpointer=checkpointer)
