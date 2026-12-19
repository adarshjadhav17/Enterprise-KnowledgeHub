import type { TraceEvent } from "../types";

export default function SecurityPanel({ events }: { events: TraceEvent[] }) {
  const accessEvents = events.filter((event) => event.event_type === "access_decision");
  const toolCalls = events.flatMap((event) => event.tool_calls);

  const allChecks = events.flatMap((event) => event.guardrails);
  const failedCount = allChecks.filter((check) => !check.passed).length;
  const deniedCount = accessEvents.filter((event) => !event.payload.allowed).length;
  const selectedCount = accessEvents.filter((event) => typeof event.payload.context_position === "number").length;
  const hasRanking = accessEvents.some((event) => event.payload.rank !== undefined);
  const allowedCount = accessEvents.filter((event) => event.payload.allowed).length;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 12 }}>
        <SummaryCard
          label="Guardrails"
          value={failedCount === 0 ? `${allChecks.length} passed` : `${failedCount} flagged`}
          detail={failedCount === 0 ? "No issues detected" : "Review flagged checks"}
          color={failedCount === 0 ? "var(--success)" : "var(--danger)"}
          symbol={failedCount === 0 ? "✓" : "!"}
        />
        <SummaryCard label="Permitted context" value={`${allowedCount} chunks`} detail={hasRanking ? `${selectedCount} selected for synthesis` : "Available to synthesis"} color="var(--success)" symbol="✓" />
        <SummaryCard
          label="Restricted context"
          value={`${deniedCount} chunks`}
          detail="Removed before synthesis"
          color={deniedCount === 0 ? "var(--success)" : "var(--warning)"}
          symbol={deniedCount === 0 ? "✓" : "−"}
        />
      </div>

      <PanelSection title="Access decisions" count={accessEvents.length} detail="RBAC result for every retrieved chunk">
        {accessEvents.map((event, index) => {
          const allowed = Boolean(event.payload.allowed);
          const statusColor = allowed ? "var(--success)" : "var(--danger)";
          return (
            <div
              key={`${event.payload.chunk_id as string}-${index}`}
              style={{
                display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16,
                padding: "11px 13px", borderRadius: 10, border: "1px solid var(--border)",
                borderLeft: `3px solid ${statusColor}`, background: "var(--bg-panel)",
              }}
            >
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 650, fontSize: 13 }}>{event.payload.title as string}</div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 6 }}>
                  {event.payload.rank !== undefined && <MetadataChip>Rank #{event.payload.rank}</MetadataChip>}
                  <MetadataChip>{event.payload.source as string}</MetadataChip>
                  {typeof event.payload.score === "number" && (
                    <MetadataChip>
                      {event.payload.retrieval_method === "tfidf" ? "TF-IDF" : event.payload.retrieval_method}
                      {" "}{event.payload.score.toFixed(3)}
                    </MetadataChip>
                  )}
                  {allowed && event.payload.context_position !== undefined && (
                    <MetadataChip>
                      {event.payload.context_position === null ? "Outside context" : `In context [${event.payload.context_position}]`}
                    </MetadataChip>
                  )}
                  <MetadataChip>{event.payload.department as string}</MetadataChip>
                  <MetadataChip>{event.payload.sensitivity as string}</MetadataChip>
                </div>
                {!allowed && (
                  <div style={{ color: "var(--ink-soft)", fontSize: 11.5, lineHeight: 1.4, marginTop: 7 }}>
                    {event.payload.denial_reason as string}
                  </div>
                )}
              </div>
              <StatusPill allowed={allowed} />
            </div>
          );
        })}
      </PanelSection>

      <PanelSection title="Guardrail checks" count={allChecks.length} detail="Input and output safety checks">
        {allChecks.map((check, index) => (
          <div
            key={`${check.check_name}-${index}`}
            style={{
              display: "flex", justifyContent: "space-between", alignItems: "center", gap: 14,
              padding: "10px 12px", borderRadius: 10, border: "1px solid var(--border)", background: "var(--bg-panel)",
            }}
          >
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 650, fontSize: 12.5 }}>{check.check_name.replace(/_/g, " ")}</div>
              <div style={{ color: "var(--ink-faint)", fontSize: 11.5, marginTop: 3 }}>{check.detail}</div>
            </div>
            <StatusPill allowed={check.passed} passLabel="PASS" failLabel="FLAGGED" />
          </div>
        ))}
      </PanelSection>

      <PanelSection title="MCP tool calls" count={toolCalls.length} detail="Search tools invoked during retrieval">
        {toolCalls.map((toolCall, index) => (
          <div
            key={`${toolCall.mcp_server}-${index}`}
            style={{ padding: "10px 12px", borderRadius: 10, border: "1px solid var(--border)", background: "var(--bg-panel)" }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <span style={{ fontWeight: 650, fontSize: 12.5, fontFamily: "var(--font-mono)" }}>
                {toolCall.mcp_server}.{toolCall.tool_name}
              </span>
              <span style={{ color: "var(--ink-faint)", fontSize: 11, fontFamily: "var(--font-mono)", whiteSpace: "nowrap" }}>
                {toolCall.latency_ms.toFixed(2)} ms
              </span>
            </div>
            <div style={{ color: "var(--ink-soft)", fontSize: 11.5, marginTop: 6, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              Query: “{String(toolCall.input.query ?? "")}” · {toolCall.output_preview}
            </div>
          </div>
        ))}
      </PanelSection>
    </div>
  );
}

function SummaryCard({ label, value, detail, color, symbol }: { label: string; value: string; detail: string; color: string; symbol: string }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12, border: "1px solid var(--border)", borderRadius: 14, padding: "13px 14px", background: "var(--bg-panel)" }}>
      <div style={{ display: "grid", placeItems: "center", width: 32, height: 32, flexShrink: 0, borderRadius: 10, background: `color-mix(in srgb, ${color} 12%, white)`, color, fontWeight: 800 }}>
        {symbol}
      </div>
      <div>
        <div style={{ color: "var(--ink-faint)", fontSize: 10.5, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em" }}>{label}</div>
        <div style={{ fontSize: 15, fontWeight: 700, marginTop: 2 }}>{value}</div>
        <div style={{ color: "var(--ink-faint)", fontSize: 11, marginTop: 1 }}>{detail}</div>
      </div>
    </div>
  );
}

function PanelSection({ title, count, detail, children }: { title: string; count: number; detail: string; children: React.ReactNode }) {
  return (
    <section>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 12, marginBottom: 10 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
            <span style={{ fontSize: 13, fontWeight: 700 }}>{title}</span>
            <span style={{ minWidth: 20, padding: "2px 6px", borderRadius: 999, background: "var(--bg-subtle)", color: "var(--ink-soft)", fontSize: 10.5, textAlign: "center" }}>{count}</span>
          </div>
          <div style={{ color: "var(--ink-faint)", fontSize: 11.5, marginTop: 2 }}>{detail}</div>
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>{children}</div>
    </section>
  );
}

function MetadataChip({ children }: { children: React.ReactNode }) {
  return (
    <span style={{ padding: "3px 7px", borderRadius: 999, background: "var(--bg-subtle)", color: "var(--ink-faint)", fontSize: 10, textTransform: "uppercase" }}>
      {children}
    </span>
  );
}

function StatusPill({ allowed, passLabel = "ALLOWED", failLabel = "DENIED" }: { allowed: boolean; passLabel?: string; failLabel?: string }) {
  const color = allowed ? "var(--success)" : "var(--danger)";
  return (
    <span style={{ padding: "4px 8px", borderRadius: 999, color, background: `color-mix(in srgb, ${color} 10%, white)`, fontSize: 10.5, fontWeight: 750, whiteSpace: "nowrap" }}>
      {allowed ? passLabel : failLabel}
    </span>
  );
}
