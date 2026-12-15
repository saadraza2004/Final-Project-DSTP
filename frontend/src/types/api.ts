export type AgentId =
  | "supervisor"
  | "order_ops_agent"
  | "policy_rag_agent"
  | "analytics_agent"
  | "FINISH";

export interface RoutingStep {
  step: number;
  from_agent: string;
  to_agent: string;
  reasoning: string;
  instruction?: string;
  timestamp: string;
}

export interface ToolEvent {
  agent: string;
  tool_name: string;
  tool_args: Record<string, unknown>;
  tool_output: string;
  status: string;
  timestamp: string;
}

export interface ChatResponse {
  thread_id: string;
  reply: string;
  agents_used: string[];
  routing_trace: RoutingStep[];
  tool_events: ToolEvent[];
  error?: string | null;
}

export interface ThreadSummary {
  thread_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  last_agent?: string | null;
  turn_count: number;
}

export interface ThreadMessage {
  role: "user" | "assistant";
  content: string;
  agent?: string | null;
}

export interface ThreadHistoryResponse {
  thread: ThreadSummary;
  messages: ThreadMessage[];
}

export interface OrderRow {
  order_id: string;
  customer_name: string;
  customer_tier: string;
  sku: string;
  product_name: string;
  quantity: number;
  total_amount: number;
  status: string;
  shipping_address: string;
  delivered_at?: string | null;
}

export interface ProductRow {
  sku: string;
  name: string;
  category: string;
  price: number;
  stock: number;
  is_final_sale: boolean;
}

export interface RefundTicket {
  ticket_id: string;
  order_id: string;
  customer_name: string;
  reason: string;
  refund_amount: number;
  status: string;
  created_at: string;
}

export interface DashboardSummary {
  orders: OrderRow[];
  products: ProductRow[];
  refund_tickets: RefundTicket[];
  total_revenue: number;
  refund_rate_percent: number;
}

export interface HealthStatus {
  status: string;
  app: string;
  model: string;
  groq_configured: boolean;
  agents: string[];
}

export interface UIMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  agents_used?: string[];
  routing_trace?: RoutingStep[];
  tool_events?: ToolEvent[];
  error?: string | null;
  isStreaming?: boolean;
}

export type StreamEvent =
  | { type: "thread_init"; thread_id: string }
  | {
      type: "supervisor_decision";
      step: number;
      next_agent: string;
      reasoning: string;
      instruction?: string;
      timestamp: string;
    }
  | {
      type: "agent_start";
      agent: string;
      label: string;
      instruction?: string;
      timestamp: string;
    }
  | {
      type: "tool_call";
      agent: string;
      tool_name: string;
      tool_args: Record<string, unknown>;
      timestamp: string;
    }
  | ({ type: "tool_result" } & ToolEvent)
  | {
      type: "agent_end";
      agent: string;
      label: string;
      summary: string;
      timestamp: string;
    }
  | ({ type: "final_response" } & ChatResponse)
  | { type: "error"; agent?: string; message: string; timestamp?: string }
  | { type: "done"; thread_id: string };
