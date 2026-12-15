import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Activity,
  Bot,
  Menu,
  MessageSquarePlus,
  PanelRightClose,
  PanelRightOpen,
  Send,
  Sparkles,
  Trash2,
  User,
  X,
} from "lucide-react";
import { apiClient } from "./api/client";
import { AGENT_STYLES, AgentBadge, AgentIcon } from "./components/AgentBadge";
import { LiveInspectorPanel } from "./components/LiveInspectorPanel";
import { RoutingTimeline } from "./components/RoutingTimeline";
import type {
  DashboardSummary,
  HealthStatus,
  RoutingStep,
  ThreadSummary,
  ToolEvent,
  UIMessage,
} from "./types/api";

const SAMPLE_PROMPTS = [
  {
    label: "Multi-Agent: Policy + Order Refund",
    prompt:
      "Check our return policy and order ORD-1002. If it is eligible for a refund due to key chatter, process the refund now.",
  },
  {
    label: "Multi-Agent: Final Sale Rejection",
    prompt:
      "Can Marcus Vance get a refund on ORD-1007 because he changed his mind? Check policy rules and the order.",
  },
  {
    label: "Order Ops: Shipping Address Change",
    prompt:
      "Update the shipping address for ORD-1003 to '500 W Madison St, Chicago, IL 60661'.",
  },
  {
    label: "Analytics + Policy: Ops Briefing",
    prompt:
      "Give me our current sales & refund rate metrics, top refund reasons, and which SKUs violate our low-stock reorder policy.",
  },
];

export function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);

  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [activeAgent, setActiveAgent] = useState<string | null>(null);
  const [showInspector, setShowInspector] = useState(true);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isResetting, setIsResetting] = useState(false);

  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const refreshMetadata = useCallback(async () => {
    try {
      const [h, t, d] = await Promise.all([
        apiClient.getHealth(),
        apiClient.listThreads(),
        apiClient.getDashboardSummary(),
      ]);
      setHealth(h);
      setThreads(t);
      setDashboard(d);
    } catch {
      // Backend might be booting
    }
  }, []);

  useEffect(() => {
    refreshMetadata();
  }, [refreshMetadata]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, activeAgent]);

  const handleNewChat = () => {
    setActiveThreadId(null);
    setMessages([]);
    setActiveAgent(null);
    setMobileMenuOpen(false);
  };

  const handleSelectThread = async (threadId: string) => {
    try {
      const data = await apiClient.getThread(threadId);
      setActiveThreadId(threadId);
      setMessages(
        data.messages.map((m, i) => ({
          id: `${threadId}-${i}`,
          role: m.role,
          content: m.content,
        }))
      );
      setMobileMenuOpen(false);
    } catch {
      // Ignore missing thread
    }
  };

  const handleDeleteThread = async (threadId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    await apiClient.deleteThread(threadId);
    if (activeThreadId === threadId) {
      handleNewChat();
    }
    refreshMetadata();
  };

  const handleResetDb = async () => {
    setIsResetting(true);
    try {
      await apiClient.resetDemoDatabase();
      await refreshMetadata();
    } finally {
      setIsResetting(false);
    }
  };

  const sendPrompt = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || isSending) return;

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;

    setInput("");
    setIsSending(true);
    setActiveAgent("supervisor");

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: trimmed },
      {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        agents_used: [],
        routing_trace: [],
        tool_events: [],
        isStreaming: true,
      },
    ]);

    const liveTrace: RoutingStep[] = [];
    const liveTools: ToolEvent[] = [];

    try {
      await apiClient.streamChat({
        message: trimmed,
        threadId: activeThreadId,
        onEvent: (evt) => {
          if (evt.type === "thread_init") {
            setActiveThreadId(evt.thread_id);
          } else if (evt.type === "supervisor_decision") {
            setActiveAgent(evt.next_agent === "FINISH" ? "supervisor" : evt.next_agent);
            liveTrace.push({
              step: evt.step,
              from_agent: "supervisor",
              to_agent: evt.next_agent,
              reasoning: evt.reasoning,
              instruction: evt.instruction,
              timestamp: evt.timestamp,
            });
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, routing_trace: [...liveTrace] } : m
              )
            );
          } else if (evt.type === "agent_start") {
            setActiveAgent(evt.agent);
          } else if (evt.type === "tool_result") {
            liveTools.push({
              agent: evt.agent,
              tool_name: evt.tool_name,
              tool_args: evt.tool_args,
              tool_output: evt.tool_output,
              status: evt.status,
              timestamp: evt.timestamp,
            });
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, tool_events: [...liveTools] } : m
              )
            );
          } else if (evt.type === "agent_end") {
            setActiveAgent("supervisor");
          } else if (evt.type === "final_response") {
            setActiveThreadId(evt.thread_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      content: evt.reply || evt.error || "No response generated.",
                      agents_used: evt.agents_used,
                      routing_trace: evt.routing_trace,
                      tool_events: evt.tool_events,
                      error: evt.error,
                      isStreaming: false,
                    }
                  : m
              )
            );
          } else if (evt.type === "error") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      content: m.content || evt.message,
                      error: evt.message,
                      isStreaming: false,
                    }
                  : m
              )
            );
          }
        },
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to connect to backend.";
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? { ...m, content: msg, error: msg, isStreaming: false }
            : m
        )
      );
    } finally {
      setIsSending(false);
      setActiveAgent(null);
      refreshMetadata();
    }
  };

  return (
    <div className="h-screen w-screen overflow-hidden bg-slate-950 text-slate-100 flex">
      {/* Left Sidebar */}
      <aside
        className={`${
          mobileMenuOpen ? "fixed inset-y-0 left-0 z-40 flex" : "hidden"
        } md:flex w-72 flex-col border-r border-slate-800 bg-slate-950 shrink-0`}
      >
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-sky-500 flex items-center justify-center shadow-lg shadow-violet-500/20">
              <Sparkles className="w-4 h-4 text-white" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-white">OpsPulse AI</h1>
              <p className="text-[11px] text-slate-400">LangGraph Multi-Agent</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="md:hidden p-1 text-slate-400 hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-3">
          <button
            type="button"
            onClick={handleNewChat}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold transition-colors cursor-pointer"
          >
            <MessageSquarePlus className="w-4 h-4" />
            New Conversation
          </button>
        </div>

        {/* Agent Roster */}
        <div className="px-3 pb-3 border-b border-slate-800/80">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 px-1 mb-2">
            Active Agent Roster
          </div>
          <div className="space-y-1.5">
            {(["supervisor", "order_ops_agent", "policy_rag_agent", "analytics_agent"] as const).map(
              (id) => {
                const info = AGENT_STYLES[id];
                const isRunning = activeAgent === id;
                return (
                  <div
                    key={id}
                    className={`flex items-center justify-between px-2.5 py-2 rounded-lg border text-xs transition-all ${
                      isRunning
                        ? "border-violet-500/60 bg-violet-500/10 text-white"
                        : "border-slate-800/70 bg-slate-900/40 text-slate-300"
                    }`}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <AgentIcon agent={id} className="w-3.5 h-3.5 shrink-0" />
                      <div className="truncate">
                        <div className="font-medium truncate">{info.label}</div>
                        <div className="text-[10px] text-slate-500 truncate">{info.description}</div>
                      </div>
                    </div>
                    <span
                      className={`w-2 h-2 rounded-full shrink-0 ${
                        isRunning ? `${info.dotClass} animate-ping` : "bg-slate-700"
                      }`}
                    />
                  </div>
                );
              }
            )}
          </div>
        </div>

        {/* Thread History */}
        <div className="flex-1 overflow-y-auto p-3 space-y-1">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 px-1 mb-1.5">
            Checkpointer Memory ({threads.length})
          </div>
          {threads.length === 0 ? (
            <p className="text-xs text-slate-500 px-1">
              Conversations persist automatically via LangGraph SQLite Checkpointer.
            </p>
          ) : (
            threads.map((t) => (
              <div
                key={t.thread_id}
                onClick={() => handleSelectThread(t.thread_id)}
                className={`group flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg cursor-pointer text-xs transition-colors ${
                  activeThreadId === t.thread_id
                    ? "bg-slate-800 text-white"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
                }`}
              >
                <div className="min-w-0">
                  <div className="truncate font-medium">{t.title}</div>
                  <div className="text-[10px] text-slate-500">
                    {t.turn_count} turn{t.turn_count === 1 ? "" : "s"}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={(e) => handleDeleteThread(t.thread_id, e)}
                  className="opacity-0 group-hover:opacity-100 p-1 text-slate-500 hover:text-rose-400 transition-opacity"
                  title="Delete thread"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Main Chat Area */}
      <main className="flex-1 flex flex-col min-w-0 h-full">
        {/* Top Bar */}
        <header className="h-14 px-4 border-b border-slate-800 bg-slate-950/90 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="md:hidden p-1.5 rounded-lg border border-slate-800 text-slate-300"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="flex items-center gap-2 text-xs">
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
                  health?.status === "ok"
                    ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
                    : "bg-rose-500/10 text-rose-300 border-rose-500/30"
                }`}
              >
                <Activity className="w-3 h-3" />
                {health ? `Connected · ${health.model}` : "Connecting to FastAPI..."}
              </span>
              {activeThreadId && (
                <span className="hidden sm:inline-block font-mono text-[11px] text-slate-500">
                  {activeThreadId}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            {activeAgent && <AgentBadge agent={activeAgent} active />}
            <button
              type="button"
              onClick={() => setShowInspector((prev) => !prev)}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-800 text-xs text-slate-300 hover:bg-slate-800 transition-colors"
            >
              {showInspector ? (
                <>
                  <PanelRightClose className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Hide Inspector</span>
                </>
              ) : (
                <>
                  <PanelRightOpen className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Live Inspector</span>
                </>
              )}
            </button>
          </div>
        </header>

        {/* Messages Feed */}
        <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-5 space-y-5">
          {messages.length === 0 ? (
            <div className="max-w-3xl mx-auto pt-6 space-y-6">
              <div className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-violet-950/30 p-6">
                <h2 className="text-xl font-bold text-white">
                  E-Commerce Operations & Customer Support Command Center
                </h2>
                <p className="text-sm text-slate-300 mt-2 leading-relaxed">
                  Powered by a <strong className="text-violet-300">LangGraph Supervisor</strong>{" "}
                  orchestrating three specialized sub-agents (
                  <span className="text-sky-300">Order Ops</span>,{" "}
                  <span className="text-emerald-300">Policy RAG</span>, and{" "}
                  <span className="text-amber-300">Analytics</span>) with persistent SQLite
                  Checkpointer memory and real-time SSE routing telemetry.
                </p>
              </div>

              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">
                  Try a Multi-Agent Workflow Prompt
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {SAMPLE_PROMPTS.map((item) => (
                    <button
                      key={item.label}
                      type="button"
                      onClick={() => sendPrompt(item.prompt)}
                      className="text-left rounded-xl border border-slate-800 bg-slate-900/60 hover:bg-slate-900 hover:border-violet-500/40 p-3.5 transition-all cursor-pointer group"
                    >
                      <div className="text-xs font-semibold text-violet-300 group-hover:text-violet-200">
                        {item.label}
                      </div>
                      <div className="text-xs text-slate-400 mt-1.5 line-clamp-2 leading-relaxed">
                        {item.prompt}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="max-w-3xl mx-auto space-y-5">
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  {msg.role === "assistant" && (
                    <div className="w-8 h-8 rounded-lg bg-violet-500/20 border border-violet-500/30 flex items-center justify-center shrink-0 mt-0.5">
                      <Bot className="w-4 h-4 text-violet-300" />
                    </div>
                  )}

                  <div
                    className={`max-w-[88%] rounded-2xl px-4 py-3 ${
                      msg.role === "user"
                        ? "bg-violet-600 text-white text-sm"
                        : "bg-slate-900/90 border border-slate-800 text-slate-100 text-sm w-full"
                    }`}
                  >
                    {msg.role === "assistant" && (
                      <>
                        {msg.agents_used && msg.agents_used.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5 mb-2.5">
                            <span className="text-[11px] text-slate-400 mr-1">Handled by:</span>
                            {msg.agents_used.map((ag) => (
                              <AgentBadge key={ag} agent={ag} />
                            ))}
                          </div>
                        )}
                        <RoutingTimeline
                          routingTrace={msg.routing_trace || []}
                          toolEvents={msg.tool_events || []}
                          activeAgent={activeAgent}
                          isStreaming={Boolean(msg.isStreaming)}
                        />
                      </>
                    )}

                    {msg.isStreaming && !msg.content ? (
                      <div className="flex items-center gap-2 text-xs text-slate-400 py-1">
                        <span className="w-2 h-2 rounded-full bg-violet-400 animate-ping" />
                        Orchestrating sub-agents...
                      </div>
                    ) : msg.role === "assistant" ? (
                      <div className="markdown-body leading-relaxed">
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                      </div>
                    ) : (
                      <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>
                    )}
                  </div>

                  {msg.role === "user" && (
                    <div className="w-8 h-8 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0 mt-0.5">
                      <User className="w-4 h-4 text-slate-300" />
                    </div>
                  )}
                </div>
              ))}
              <div ref={chatEndRef} />
            </div>
          )}
        </div>

        {/* Prompt Composer */}
        <div className="p-4 border-t border-slate-800 bg-slate-950/95 shrink-0">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendPrompt(input);
            }}
            className="max-w-3xl mx-auto flex items-end gap-2.5"
          >
            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendPrompt(input);
                }
              }}
              placeholder="Ask about an order (ORD-1001..ORD-1012), store policy, refund processing, or sales analytics..."
              className="flex-1 resize-none rounded-xl border border-slate-700 bg-slate-900 px-4 py-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-violet-500 transition-colors"
            />
            <button
              type="submit"
              disabled={isSending || !input.trim()}
              className="px-4 py-3 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-40 disabled:cursor-not-allowed text-white flex items-center gap-1.5 text-sm font-medium transition-colors cursor-pointer"
            >
              <Send className="w-4 h-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </div>
      </main>

      {/* Right Live Inspector */}
      {showInspector && (
        <div className="hidden lg:block h-full shrink-0">
          <LiveInspectorPanel
            dashboard={dashboard}
            activeAgent={activeAgent}
            onRefresh={refreshMetadata}
            onResetDb={handleResetDb}
            isResetting={isResetting}
          />
        </div>
      )}
    </div>
  );
}

export default App;
