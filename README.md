# OpsPulse AI — LangGraph Multi-Agent E-Commerce Operations & Support

A full-stack AI application powered by a **LangGraph Supervisor-Subagent** architecture, **Groq (`llama-3.3-70b-versatile`)**, **FastAPI** (REST + SSE streaming), **SQLite Checkpointer** conversation memory, and a **React + TypeScript + Tailwind CSS** live routing UI.

---

## Architecture Diagram

![OpsPulse AI System Architecture](docs/architecture.svg)

```mermaid
flowchart TB
    UI["React + Vite + Tailwind UI<br/>(Live Routing Trace & Store DB Inspector)"]
    API["FastAPI Backend<br/>REST + SSE (/api/chat, /api/chat/stream)"]
    CKPT[("LangGraph AsyncSqliteSaver<br/>Thread Checkpointer Memory")]
    SUP["Central Supervisor Agent<br/>(Structured Routing + Synthesis)"]

    OA["Order Ops Agent<br/>(Database & API Action Agent)"]
    PA["Policy RAG Agent<br/>(TF-IDF Store Policy Retriever)"]
    AA["Analytics Agent<br/>(Sales, Refund & Stock Insights)"]

    DB[("SQLite Store DB<br/>Customers, Products, Orders, Refund Tickets")]
    KB[("Store Policy Knowledge Base<br/>Returns, Shipping, Warranty, Tiers, Ops")]

    UI <-->|"HTTP / SSE Stream"| API
    API <--> SUP
    SUP <--> CKPT
    SUP -->|"route"| OA
    SUP -->|"route"| PA
    SUP -->|"route"| AA
    OA -->|"report"| SUP
    PA -->|"report"| SUP
    AA -->|"report"| SUP
    OA <-->|"lookup_order, process_refund_request,<br/>update_shipping_address, check_inventory"| DB
    AA -->|"get_sales_and_refund_metrics,<br/>analyze_refund_reasons, get_inventory_health_report"| DB
    PA -->|"search_store_policies, list_policy_topics"| KB
```

---

## Key Features

1. **LangGraph Multi-Agent Supervisor (`backend/app/agents/graph.py`)**:
   - **Supervisor Agent**: Routes user queries dynamically using Pydantic structured output (`SupervisorDecision`) across 3 specialized sub-agents, supports multi-hop sequential orchestration (e.g., check policy -> check order -> mutate DB), enforces loop guards (`MAX_GRAPH_STEPS`), and synthesizes grounded final responses.
   - **Order Ops Agent**: Executes real SQLite reads/writes (`lookup_order`, `list_customer_orders`, `check_inventory`, `process_refund_request`, `update_shipping_address`) enforcing business rules (e.g., 30-day vs 45-day VIP window, final-sale exceptions, pre-shipment address lock).
   - **Policy RAG Agent**: Performs local TF-IDF cosine retrieval over structured store policies (`POL-RETURNS-01..03`, `POL-SHIPPING-01..02`, `POL-WARRANTY-01`, `POL-LOYALTY-01`, `POL-OPS-01`) with relevance scores and citations.
   - **Analytics Agent**: Computes net revenue, refund rates, refund reason breakdowns, and critical/low-stock inventory alerts.
   - **Persistent State & Memory**: Uses `AsyncSqliteSaver` keyed by `thread_id` so multi-turn conversations persist across restarts.

2. **FastAPI Backend (`backend/app/`)**:
   - `GET /api/health` — Backend health, active model, and registered agents.
   - `POST /api/chat` — Synchronous multi-agent execution returning reply, `routing_trace`, and `tool_events`.
   - `POST /api/chat/stream` — Server-Sent Events (`text/event-stream`) emitting live `supervisor_decision`, `agent_start`, `tool_call`, `tool_result`, `agent_end`, and `final_response` events.
   - `GET /api/threads`, `GET /api/threads/{thread_id}`, `DELETE /api/threads/{thread_id}` — Thread memory management via Checkpointer.
   - `GET /api/dashboard/summary` & `POST /api/dashboard/reset` — Live database inspector & demo seed reset.

3. **React + TypeScript Frontend (`frontend/`)**:
   - Real-time **LangGraph Execution Trace** showing every Supervisor routing hop and expandable tool arguments/outputs.
   - **Active Agent Roster** with live execution indicators.
   - **Live Store DB Inspector** showing Orders, Refund Tickets, and Inventory Alerts updating automatically after agent actions.
   - **Checkpointer Thread Sidebar** to switch between persisted conversations.

---

## Project Structure

```text
dstp/
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py                  # FastAPI app + AsyncSqliteSaver lifespan
│   │   ├── api/routes.py            # REST + SSE endpoints
│   │   ├── agents/
│   │   │   ├── state.py             # AgentState + SupervisorDecision schemas
│   │   │   ├── graph.py             # Supervisor & Sub-Agent StateGraph
│   │   │   └── tools/               # Order Ops, Policy RAG, Analytics tools
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic BaseSettings
│   │   │   └── database.py          # SQLite schema & realistic seed data
│   │   ├── models/schemas.py        # Pydantic request/response contracts
│   │   ├── rag/knowledge_base.py    # TF-IDF store policy retriever
│   │   └── services/thread_service.py
│   └── tests/                       # Unit & FastAPI/SSE integration tests
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── api/client.ts            # Typed REST + SSE stream client
        ├── types/api.ts
        └── components/
            ├── AgentBadge.tsx
            ├── RoutingTimeline.tsx
            └── LiveInspectorPanel.tsx
```

---

## Setup & Running Locally

### 1. Configure Environment Variables

Copy `.env.example` to `.env` in the repository root and add your Groq API key:

```bash
cp .env.example .env
# Edit .env and set GROQ_API_KEY=your_actual_key
```

### 2. Start the FastAPI Backend

Using `uv` (recommended):

```bash
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

Or with standard `pip`:

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

Run backend tests:

```bash
cd backend
uv run pytest -v
```

### 3. Start the React Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

---

## Sample Prompts to Test Multi-Agent Routing

1. **Multi-Hop Policy + Order Action (Policy RAG -> Order Ops -> Supervisor)**:
   > "Check our return policy and order ORD-1002. If it is eligible for a refund due to key chatter, process the refund now."
2. **Policy Exception Enforcement (Policy RAG -> Order Ops)**:
   > "Can Marcus Vance get a refund on ORD-1007 because he changed his mind? Check policy rules and the order."
3. **Database Mutation with State Rules (Order Ops)**:
   > "Update the shipping address for ORD-1003 to '500 W Madison St, Chicago, IL 60661'."
4. **Operations Analytics + Policy Compliance (Analytics -> Policy RAG)**:
   > "Give me our current sales & refund rate metrics, top refund reasons, and which SKUs violate our low-stock reorder policy."
5. **Follow-Up Memory Test (Same Thread)**:
   > Follow up with: "What about ORD-1004 — can we change its shipping address too?"
