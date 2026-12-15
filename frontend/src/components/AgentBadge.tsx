import { BarChart3, BookOpen, CheckCircle2, Cpu, Database } from "lucide-react";

export const AGENT_STYLES: Record<
  string,
  {
    label: string;
    shortLabel: string;
    badgeClass: string;
    dotClass: string;
    description: string;
  }
> = {
  supervisor: {
    label: "Supervisor Agent",
    shortLabel: "Supervisor",
    badgeClass: "bg-violet-500/15 text-violet-300 border-violet-500/35",
    dotClass: "bg-violet-400",
    description: "Central orchestrator routing & synthesis",
  },
  order_ops_agent: {
    label: "Order Ops Agent",
    shortLabel: "Order Ops",
    badgeClass: "bg-sky-500/15 text-sky-300 border-sky-500/35",
    dotClass: "bg-sky-400",
    description: "SQLite orders, inventory & refund mutations",
  },
  policy_rag_agent: {
    label: "Policy RAG Agent",
    shortLabel: "Policy RAG",
    badgeClass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
    dotClass: "bg-emerald-400",
    description: "TF-IDF store policy & warranty retrieval",
  },
  analytics_agent: {
    label: "Analytics Agent",
    shortLabel: "Analytics",
    badgeClass: "bg-amber-500/15 text-amber-300 border-amber-500/35",
    dotClass: "bg-amber-400",
    description: "Revenue, refund rates & stock health metrics",
  },
  FINISH: {
    label: "Synthesize & Finish",
    shortLabel: "FINISH",
    badgeClass: "bg-teal-500/15 text-teal-300 border-teal-500/35",
    dotClass: "bg-teal-400",
    description: "Task complete",
  },
};

export function AgentIcon({ agent, className = "w-3.5 h-3.5" }: { agent: string; className?: string }) {
  switch (agent) {
    case "order_ops_agent":
      return <Database className={className} />;
    case "policy_rag_agent":
      return <BookOpen className={className} />;
    case "analytics_agent":
      return <BarChart3 className={className} />;
    case "FINISH":
      return <CheckCircle2 className={className} />;
    default:
      return <Cpu className={className} />;
  }
}

export function AgentBadge({
  agent,
  active = false,
}: {
  agent: string;
  active?: boolean;
}) {
  const style = AGENT_STYLES[agent] || AGENT_STYLES.supervisor;
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${style.badgeClass}`}
    >
      {active ? (
        <span className={`w-1.5 h-1.5 rounded-full ${style.dotClass} animate-ping`} />
      ) : (
        <AgentIcon agent={agent} className="w-3 h-3" />
      )}
      {style.shortLabel}
    </span>
  );
}
