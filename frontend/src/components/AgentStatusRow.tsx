import { agentStatuses, statusColors } from "../agentStatus";
import type { AgentName, TraceEvent } from "../types";
import { AGENT_CSS_VAR, AGENT_LABELS } from "../types";

const AGENT_ORDER = Object.keys(AGENT_LABELS) as AgentName[];

export default function AgentStatusRow({ events }: { events: TraceEvent[] }) {
  const statuses = agentStatuses(events);
  return (
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
      {AGENT_ORDER.map((agent) => {
        const state = statuses.get(agent) ?? "idle";
        const colorVar = statusColors[state] ?? AGENT_CSS_VAR[agent];
        return (
          <div
            key={agent}
            style={{
              display: "flex", alignItems: "center", gap: 6,
              padding: "6px 12px", borderRadius: 999, fontSize: 12.5, fontWeight: 600,
              border: `1px solid ${state === "idle" ? "var(--border)" : `var(${colorVar})`}`,
              color: state === "idle" ? "var(--ink-faint)" : `var(${colorVar})`,
              background: state === "idle" ? "var(--bg-subtle)" : `var(${colorVar}-soft, var(--bg-subtle))`,
              opacity: state === "idle" ? 0.6 : 1,
              transition: "all 200ms ease",
            }}
          >
            <span
              style={{
                width: 7, height: 7, borderRadius: "50%",
                background: `var(${colorVar})`,
                opacity: state === "idle" ? 0.3 : 1,
                animation: state === "active" ? "pulse 1.1s ease-in-out infinite" : "none",
              }}
            />
            {AGENT_LABELS[agent]}
            {statusColors[state] && <span>· {state}</span>}
            {state === "done" && <span style={{ fontSize: 11 }}>✓</span>}
          </div>
        );
      })}
      <style>{`
        @keyframes pulse {
          0%, 100% { transform: scale(1); opacity: 1; }
          50% { transform: scale(1.6); opacity: 0.5; }
        }
      `}</style>
    </div>
  );
}
