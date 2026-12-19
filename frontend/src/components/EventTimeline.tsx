import type { TraceEvent } from "../types";
import { AGENT_CSS_VAR, AGENT_LABELS } from "../types";

export default function EventTimeline({ events }: { events: TraceEvent[] }) {
  return (
    <div style={{ position: "relative", display: "flex", flexDirection: "column", gap: 10, paddingLeft: 22 }}>
      <div style={{ position: "absolute", left: 6, top: 12, bottom: 12, width: 2, background: "var(--border)" }} />

      {events.map((event, index) => {
        const color = `var(${event.agent ? AGENT_CSS_VAR[event.agent] : "--query"})`;
        return (
          <div key={`${event.timestamp}-${index}`} style={{ position: "relative" }}>
            <div
              style={{
                position: "absolute", left: -20, top: 17, width: 10, height: 10,
                borderRadius: "50%", background: color, border: "2px solid var(--bg)",
                boxShadow: "0 0 0 1px var(--border)",
              }}
            />
            <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: "11px 13px", background: "var(--bg-panel)" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color }}>
                    {event.agent ? AGENT_LABELS[event.agent] : "System"}
                  </span>
                  <span style={{ padding: "3px 7px", borderRadius: 999, background: "var(--bg-subtle)", color: "var(--ink-soft)", fontSize: 10.5, fontWeight: 600 }}>
                    {event.event_type.replace(/_/g, " ")}
                  </span>
                </div>
                <time style={{ color: "var(--ink-faint)", fontSize: 10.5, fontFamily: "var(--font-mono)" }}>
                  {new Date(event.timestamp).toLocaleTimeString(undefined, { hour12: false })}
                </time>
              </div>

              {event.message && <div style={{ fontSize: 13, lineHeight: 1.45, marginTop: 7 }}>{event.message}</div>}

              {(event.latency_ms != null || event.token_usage || event.skill) && (
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 9 }}>
                  {event.latency_ms != null && <DetailChip>{event.latency_ms.toFixed(0)} ms</DetailChip>}
                  {event.token_usage && <DetailChip>{event.token_usage.total_tokens.toLocaleString()} tokens</DetailChip>}
                  {event.token_usage && <DetailChip>${event.token_usage.cost_usd.toFixed(4)}</DetailChip>}
                  {event.skill && <DetailChip>skill: {event.skill}</DetailChip>}
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function DetailChip({ children }: { children: React.ReactNode }) {
  return (
    <span style={{ padding: "3px 7px", borderRadius: 6, background: "var(--bg-subtle)", color: "var(--ink-faint)", fontSize: 10.5, fontFamily: "var(--font-mono)" }}>
      {children}
    </span>
  );
}
