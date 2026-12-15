from __future__ import annotations

from typing import Any, List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000, description="User query or command.")
    thread_id: Optional[str] = Field(
        default=None,
        description="Conversation thread ID for LangGraph Checkpointer memory. Omit to start a new thread.",
    )


class RoutingStepSchema(BaseModel):
    step: int
    from_agent: str
    to_agent: str
    reasoning: str
    instruction: str = ""
    timestamp: str


class ToolEventSchema(BaseModel):
    agent: str
    tool_name: str
    tool_args: dict[str, Any] = Field(default_factory=dict)
    tool_output: str
    status: str = "success"
    timestamp: str


class ChatResponse(BaseModel):
    thread_id: str
    reply: str
    agents_used: List[str] = Field(default_factory=list)
    routing_trace: List[RoutingStepSchema] = Field(default_factory=list)
    tool_events: List[ToolEventSchema] = Field(default_factory=list)
    error: Optional[str] = None


class ThreadSummarySchema(BaseModel):
    thread_id: str
    title: str
    created_at: str
    updated_at: str
    last_agent: Optional[str] = None
    turn_count: int = 0


class ThreadMessageSchema(BaseModel):
    role: str
    content: str
    agent: Optional[str] = None


class ThreadHistoryResponse(BaseModel):
    thread: ThreadSummarySchema
    messages: List[ThreadMessageSchema] = Field(default_factory=list)


class OrderRowSchema(BaseModel):
    order_id: str
    customer_name: str
    customer_tier: str
    sku: str
    product_name: str
    quantity: int
    total_amount: float
    status: str
    shipping_address: str
    delivered_at: Optional[str] = None


class ProductRowSchema(BaseModel):
    sku: str
    name: str
    category: str
    price: float
    stock: int
    is_final_sale: bool


class RefundTicketSchema(BaseModel):
    ticket_id: str
    order_id: str
    customer_name: str
    reason: str
    refund_amount: float
    status: str
    created_at: str


class DashboardSummaryResponse(BaseModel):
    orders: List[OrderRowSchema]
    products: List[ProductRowSchema]
    refund_tickets: List[RefundTicketSchema]
    total_revenue: float
    refund_rate_percent: float


class HealthResponse(BaseModel):
    status: str
    app: str
    model: str
    groq_configured: bool
    agents: List[str]
