import { useState } from "react";
import { Database, GitBranch, RefreshCw, RotateCcw, Ticket } from "lucide-react";
import type { DashboardSummary } from "../types/api";
import { AGENT_STYLES, AgentIcon } from "./AgentBadge";

interface LiveInspectorPanelProps {
  dashboard: DashboardSummary | null;
  activeAgent: string | null;
  onRefresh: () => void;
  onResetDb: () => void;
  isResetting: boolean;
}

const STATUS_BADGES: Record<string, string> = {
  delivered: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  processing: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  shipped: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  refunded: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  cancelled: "bg-slate-600/20 text-slate-400 border-slate-600/30",
};

export function LiveInspectorPanel({
  dashboard,
  activeAgent,
  onRefresh,
  onResetDb,
  isResetting,
}: LiveInspectorPanelProps) {
  const [tab, setTab] = useState<"db" | "topology">("db");

  return (
    <aside className="w-full lg:w-96 border-l border-slate-800 bg-slate-950/90 flex flex-col h-full">
      <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-1 bg-slate-900 p-1 rounded-lg border border-slate-800">
          <button
            type="button"
            onClick={() => setTab("db")}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
              tab === "db" ? "bg-slate-800 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Database className="w-3.5 h-3.5" />
            Live Store DB
          </button>
          <button
            type="button"
            onClick={() => setTab("topology")}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
              tab === "topology" ? "bg-slate-800 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <GitBranch className="w-3.5 h-3.5" />
            Graph Topology
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onRefresh}
            title="Refresh DB State"
            className="p-1.5 rounded-lg border border-slate-800 text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={onResetDb}
            disabled={isResetting}
            title="Reset Seed Data"
            className="p-1.5 rounded-lg border border-slate-800 text-slate-400 hover:text-amber-300 hover:bg-slate-800 transition-colors disabled:opacity-50"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {tab === "db" ? (
          dashboard ? (
            <>
              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                  <div className="text-[11px] text-slate-400">Net Revenue</div>
                  <div className="text-lg font-bold text-white mt-0.5">
                    ${dashboard.total_revenue.toLocaleString()}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                  <div className="text-[11px] text-slate-400">Refund Rate</div>
                  <div className="text-lg font-bold text-amber-300 mt-0.5">
                    {dashboard.refund_rate_percent}%
                  </div>
                </div>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  Orders ({dashboard.orders.length})
                </h3>
                <div className="space-y-2">
                  {dashboard.orders.map((ord) => (
                    <div
                      key={ord.order_id}
                      className="rounded-lg border border-slate-800/90 bg-slate-900/60 p-2.5 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-slate-200">{ord.order_id}</span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase border ${
                            STATUS_BADGES[ord.status] || "bg-slate-800 text-slate-300"
                          }`}
                        >
                          {ord.status}
                        </span>
                      </div>
                      <div className="text-slate-300 truncate">{ord.product_name}</div>
                      <div className="flex items-center justify-between text-[11px] text-slate-400">
                        <span>
                          {ord.customer_name} ({ord.customer_tier})
                        </span>
                        <span className="font-mono text-slate-200">${ord.total_amount}</span>
                      </div>
                      <div className="text-[11px] text-slate-500 truncate">{ord.shipping_address}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2 flex items-center gap-1.5">
                  <Ticket className="w-3.5 h-3.5" />
                  Refund Tickets ({dashboard.refund_tickets.length})
                </h3>
                <div className="space-y-1.5">
                  {dashboard.refund_tickets.map((t) => (
                    <div
                      key={t.ticket_id}
                      className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-2 text-xs flex items-center justify-between"
                    >
                      <div>
                        <span className="font-mono font-semibold text-amber-300">{t.ticket_id}</span>
                        <span className="text-slate-400 ml-1.5">({t.order_id})</span>
                        <div className="text-[11px] text-slate-400">{t.reason}</div>
                      </div>
                      <span className="font-mono text-amber-200">${t.refund_amount}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  Inventory Alerts
                </h3>
                <div className="space-y-1.5">
                  {dashboard.products.slice(0, 5).map((p) => (
                    <div
                      key={p.sku}
                      className="rounded-lg border border-slate-800 bg-slate-900/50 px-2.5 py-2 text-xs flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="text-slate-200 truncate">{p.name}</div>
                        <div className="text-[11px] text-slate-500 font-mono">{p.sku}</div>
                      </div>
                      <span
                        className={`shrink-0 px-2 py-0.5 rounded text-[10px] font-semibold ${
                          p.stock <= 2
                            ? "bg-rose-500/15 text-rose-300"
                            : p.stock <= 5
                            ? "bg-amber-500/15 text-amber-300"
                            : "bg-emerald-500/15 text-emerald-300"
                        }`}
                      >
                        {p.stock} left
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          ) : (
            <div className="text-xs text-slate-500">Loading store database...</div>
          )
        ) : (
          <div className="space-y-3 text-xs">
            <div className="rounded-xl border border-violet-500/30 bg-violet-500/10 p-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-semibold text-violet-200">
                  <AgentIcon agent="supervisor" className="w-4 h-4" />
                  Central Supervisor Node
                </div>
                {activeAgent === "supervisor" && (
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-violet-500/30 text-violet-100 animate-pulse">
                    Active
                  </span>
                )}
              </div>
              <p className="text-slate-300 mt-1.5 leading-relaxed">
                Uses structured Groq routing (`SupervisorDecision`) with persistent `AsyncSqliteSaver`
                checkpointer memory across turns.
              </p>
            </div>

            <div className="flex justify-center text-slate-500 text-[11px] font-mono">
              ↓ Conditional Graph Edges ↑
            </div>

            {(["order_ops_agent", "policy_rag_agent", "analytics_agent"] as const).map((id) => {
              const info = AGENT_STYLES[id];
              const isActive = activeAgent === id;
              return (
                <div
                  key={id}
                  className={`rounded-xl border p-3 transition-all ${
                    isActive
                      ? "border-white/40 bg-slate-800/90 shadow-lg"
                      : "border-slate-800 bg-slate-900/60"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 font-semibold text-slate-100">
                      <AgentIcon agent={id} className="w-4 h-4" />
                      {info.label}
                    </div>
                    {isActive && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 animate-pulse">
                        Running
                      </span>
                    )}
                  </div>
                  <p className="text-slate-400 mt-1">{info.description}</p>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
}
