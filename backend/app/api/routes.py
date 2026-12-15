from __future__ import annotations

import json
from typing import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage

from app.agents.graph import AGENT_METADATA
from app.core.config import get_settings
from app.core.database import get_db_connection, init_database
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    DashboardSummaryResponse,
    HealthResponse,
    OrderRowSchema,
    ProductRowSchema,
    RefundTicketSchema,
    ThreadHistoryResponse,
    ThreadSummarySchema,
)
from app.services import thread_service

router = APIRouter(prefix="/api", tags=["opspulse"])


def _sse_format(event_type: str, data: dict) -> str:
    payload = {"type": event_type, **data}
    return f"data: {json.dumps(payload)}\n\n"


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app="OpsPulse AI Multi-Agent Support",
        model=settings.groq_supervisor_model,
        groq_configured=bool(settings.groq_api_key.strip()),
        agents=list(AGENT_METADATA.keys()),
    )


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(payload: ChatRequest, request: Request) -> ChatResponse:
    graph = request.app.state.graph
    thread_id = thread_service.ensure_thread(payload.thread_id, payload.message)
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 30}

    try:
        final_state = await graph.ainvoke(
            {"messages": [HumanMessage(content=payload.message)]},
            config=config,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Multi-agent execution failed: {exc}") from exc

    reply = final_state.get("final_response") or ""
    if not reply and final_state.get("messages"):
        last = final_state["messages"][-1]
        reply = last.content if isinstance(last.content, str) else str(last.content)

    agents_used = list(final_state.get("agents_invoked") or [])
    thread_service.touch_thread(thread_id, agents_used)

    return ChatResponse(
        thread_id=thread_id,
        reply=reply,
        agents_used=agents_used,
        routing_trace=list(final_state.get("routing_trace") or []),
        tool_events=list(final_state.get("tool_events") or []),
        error=final_state.get("error"),
    )


@router.post("/chat/stream")
async def chat_stream_endpoint(payload: ChatRequest, request: Request) -> StreamingResponse:
    graph = request.app.state.graph
    thread_id = thread_service.ensure_thread(payload.thread_id, payload.message)
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 30}

    async def event_generator() -> AsyncIterator[str]:
        yield _sse_format("thread_init", {"thread_id": thread_id})
        final_state_values: dict = {}

        try:
            async for mode, chunk in graph.astream(
                {"messages": [HumanMessage(content=payload.message)]},
                config=config,
                stream_mode=["custom", "values"],
            ):
                if mode == "custom" and isinstance(chunk, dict):
                    evt_type = chunk.get("type", "event")
                    yield f"data: {json.dumps(chunk)}\n\n"
                elif mode == "values" and isinstance(chunk, dict):
                    final_state_values = chunk

            reply = final_state_values.get("final_response") or ""
            if not reply and final_state_values.get("messages"):
                last = final_state_values["messages"][-1]
                reply = last.content if isinstance(last.content, str) else str(last.content)

            agents_used = list(final_state_values.get("agents_invoked") or [])
            thread_service.touch_thread(thread_id, agents_used)

            yield _sse_format(
                "final_response",
                {
                    "thread_id": thread_id,
                    "reply": reply,
                    "agents_used": agents_used,
                    "routing_trace": list(final_state_values.get("routing_trace") or []),
                    "tool_events": list(final_state_values.get("tool_events") or []),
                    "error": final_state_values.get("error"),
                },
            )
        except Exception as exc:
            yield _sse_format("error", {"thread_id": thread_id, "message": str(exc)})
        finally:
            yield _sse_format("done", {"thread_id": thread_id})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/threads", response_model=list[ThreadSummarySchema])
async def list_threads_endpoint() -> list[ThreadSummarySchema]:
    return thread_service.list_threads()


@router.get("/threads/{thread_id}", response_model=ThreadHistoryResponse)
async def get_thread_endpoint(thread_id: str, request: Request) -> ThreadHistoryResponse:
    thread = thread_service.get_thread(thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail=f"Thread '{thread_id}' not found.")
    messages = await thread_service.get_thread_messages(request.app.state.graph, thread_id)
    return ThreadHistoryResponse(thread=thread, messages=messages)


@router.delete("/threads/{thread_id}")
async def delete_thread_endpoint(thread_id: str) -> dict:
    deleted = thread_service.delete_thread(thread_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Thread '{thread_id}' not found.")
    return {"deleted": True, "thread_id": thread_id}


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
async def dashboard_summary_endpoint() -> DashboardSummaryResponse:
    with get_db_connection() as conn:
        order_rows = conn.execute(
            """
            SELECT o.order_id, c.name AS customer_name, c.tier AS customer_tier,
                   o.sku, p.name AS product_name, o.quantity, o.total_amount,
                   o.status, o.shipping_address, o.delivered_at
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            JOIN products p ON o.sku = p.sku
            ORDER BY o.order_id ASC
            """
        ).fetchall()
        product_rows = conn.execute(
            "SELECT sku, name, category, price, stock, is_final_sale FROM products ORDER BY stock ASC"
        ).fetchall()
        ticket_rows = conn.execute(
            """
            SELECT r.ticket_id, r.order_id, c.name AS customer_name, r.reason,
                   r.refund_amount, r.status, r.created_at
            FROM refund_tickets r
            JOIN customers c ON r.customer_id = c.customer_id
            ORDER BY r.created_at DESC
            """
        ).fetchall()

    orders = [OrderRowSchema(**dict(r)) for r in order_rows]
    products = [
        ProductRowSchema(**{**dict(r), "is_final_sale": bool(r["is_final_sale"])})
        for r in product_rows
    ]
    refund_tickets = [RefundTicketSchema(**dict(r)) for r in ticket_rows]

    non_cancelled = [o for o in orders if o.status != "cancelled"]
    total_revenue = round(sum(o.total_amount for o in non_cancelled if o.status != "refunded"), 2)
    refunded_count = sum(1 for o in non_cancelled if o.status == "refunded")
    refund_rate = round((refunded_count / len(non_cancelled)) * 100, 1) if non_cancelled else 0.0

    return DashboardSummaryResponse(
        orders=orders,
        products=products,
        refund_tickets=refund_tickets,
        total_revenue=total_revenue,
        refund_rate_percent=refund_rate,
    )


@router.post("/dashboard/reset")
async def reset_demo_database() -> dict:
    """Reset orders, products, customers, and refund_tickets back to initial demo seed data."""
    with get_db_connection() as conn:
        conn.executescript(
            """
            DELETE FROM refund_tickets;
            DELETE FROM orders;
            DELETE FROM products;
            DELETE FROM customers;
            """
        )
    init_database()
    return {"reset": True}
