import { useState } from "react";
import { ArrowRight, ChevronDown, ChevronRight, Terminal, Wrench } from "lucide-react";
import type { RoutingStep, ToolEvent } from "../types/api";
import { AgentBadge } from "./AgentBadge";

interface RoutingTimelineProps {
  routingTrace: RoutingStep[];
  toolEvents: ToolEvent[];
  activeAgent?: string | null;
  isStreaming?: boolean;
}

export function RoutingTimeline({
  routingTrace,
  toolEvents,
  activeAgent,
  isStreaming = false,
}: RoutingTimelineProps) {
  const [expanded, setExpanded] = useState(true);
  const [openToolIdx, setOpenToolIdx] = useState<number | null>(null);

  if (routingTrace.length === 0 && toolEvents.length === 0 && !isStreaming) {
    return null;
  }

  return (
    <div className="mb-3 rounded-xl border border-slate-800 bg-slate-900/80 overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full flex items-center justify-between px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800/50 transition-colors"
      >
        <div className="flex items-center gap-2">
          {expanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
          <span>LangGraph Execution Trace</span>
          <span className="text-slate-500">
            ({routingTrace.length} route{routingTrace.length === 1 ? "" : "s"}, {toolEvents.length} tool
            {toolEvents.length === 1 ? "" : "s"})
          </span>
        </div>
        {isStreaming && activeAgent && <AgentBadge agent={activeAgent} active />}
      </button>

      {expanded && (
        <div className="px-3.5 pb-3 pt-1 space-y-2.5 border-t border-slate-800/80">
          {routingTrace.map((step, idx) => (
            <div key={`${step.step}-${idx}`} className="flex flex-col gap-1 text-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-mono text-slate-500">#{step.step}</span>
                <AgentBadge agent={step.from_agent} />
                <ArrowRight className="w-3 h-3 text-slate-500" />
                <AgentBadge
                  agent={step.to_agent}
                  active={isStreaming && activeAgent === step.to_agent}
                />
              </div>
              <p className="text-slate-400 pl-6 leading-relaxed">{step.reasoning}</p>
            </div>
          ))}

          {toolEvents.length > 0 && (
            <div className="pt-1 space-y-1.5">
              <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
                <Wrench className="w-3 h-3" />
                Tool Invocations
              </div>
              {toolEvents.map((tool, idx) => {
                const isOpen = openToolIdx === idx;
                return (
                  <div
                    key={`${tool.tool_name}-${idx}`}
                    className="rounded-lg border border-slate-800 bg-slate-950/70"
                  >
                    <button
                      type="button"
                      onClick={() => setOpenToolIdx(isOpen ? null : idx)}
                      className="w-full flex items-center justify-between px-2.5 py-1.5 text-xs hover:bg-slate-900/80 transition-colors"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <Terminal className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        <AgentBadge agent={tool.agent} />
                        <code className="text-sky-300 font-mono truncate">
                          {tool.tool_name}({JSON.stringify(tool.tool_args)})
                        </code>
                      </div>
                      <span
                        className={`ml-2 shrink-0 px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                          tool.status === "success"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-rose-500/15 text-rose-300"
                        }`}
                      >
                        {tool.status}
                      </span>
                    </button>
                    {isOpen && (
                      <pre className="px-3 py-2 text-[11px] text-slate-300 font-mono overflow-x-auto border-t border-slate-800/80 max-h-56 overflow-y-auto whitespace-pre-wrap">
                        {tool.tool_output}
                      </pre>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
