import type { AgentName, RetrievalMetrics, TraceEvent } from "../types";
import { AGENT_CSS_VAR, AGENT_LABELS } from "../types";

interface AgentMetric {
  agent: AgentName;
  latency_ms: number;
  tokens: number;
  cost_usd: number;
  retrieval?: RetrievalMetrics;
}

function aggregate(events: TraceEvent[]): AgentMetric[] {
  const byAgent = new Map<AgentName, AgentMetric>();
  for (const event of events) {
    if (!event.agent) continue;
    const metric = byAgent.get(event.agent) ?? {
      agent: event.agent,
      latency_ms: 0,
      tokens: 0,
      cost_usd: 0,
    };
    metric.latency_ms += event.latency_ms ?? 0;
    metric.tokens += event.token_usage?.total_tokens ?? 0;
    metric.cost_usd += event.token_usage?.cost_usd ?? 0;
    if (event.retrieval) {
      metric.retrieval = event.retrieval;
      metric.cost_usd += event.retrieval.embedding_cost_usd;
    }
    byAgent.set(event.agent, metric);
  }
  return Array.from(byAgent.values());
}

export default function MetricsPanel({ events }: { events: TraceEvent[] }) {
  const metrics = aggregate(events);
  const totalLatency = metrics.reduce((sum, metric) => sum + metric.latency_ms, 0);
  const totalCost = metrics.reduce((sum, metric) => sum + metric.cost_usd, 0);
  const totalTokens = metrics.reduce((sum, metric) => sum + metric.tokens, 0);
  const traceId = events.find((e) => e.event_type === "run_started")?.payload.langsmith_trace_id;
  const searches = events.flatMap((e) => e.retrieval ? [e.retrieval] : []);
  const syncPages = searches.reduce((sum, item) => sum + (item.sync_pages ?? 0), 0);
  const syncRetries = searches.reduce((sum, item) => sum + (item.sync_retries ?? 0), 0);
  const rateLimits = searches.reduce((sum, item) => sum + (item.sync_rate_limits ?? 0), 0);
  const embeddingTokens = searches.reduce((sum, item) => sum + item.embedding_tokens, 0);
  const embeddingCalls = searches.reduce((sum, item) => sum + item.embedding_calls, 0);
  const embeddingCost = searches.reduce((sum, item) => sum + item.embedding_cost_usd, 0);
  const incomplete = searches.some((item) => item.embedding_failures || item.embedding_usage_missing);
  const decisions = events.filter((e) => e.event_type === "access_decision");
  const selected = decisions.filter((e) => typeof e.payload.context_position === "number");
  const maxLatency = Math.max(...metrics.map((metric) => metric.latency_ms), 1);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 12 }}>
        <StatBox label="Agent latency" value={`${totalLatency.toFixed(0)} ms`} detail="Combined measured time" tone="var(--query)" />
        <StatBox label="Chat tokens" value={totalTokens.toLocaleString()} detail="Input and output" tone="var(--synthesis)" />
        <StatBox label="Estimated cost" value={`$${totalCost.toFixed(8)}`} detail={incomplete ? "Partial estimate · missing usage" : "Chat and embedding usage"} tone="var(--warning)" />
        {searches.length > 0 && (
          <StatBox label="Embedding tokens" value={embeddingTokens.toLocaleString()}
            detail={`${embeddingCalls} SDK calls · $${embeddingCost.toFixed(8)}`} tone="var(--permission)" />
        )}
      </div>

      {traceId && (
        <div style={{ fontSize: 13, color: "var(--ink-soft)", overflowWrap: "anywhere" }}>
          LangSmith trace ID <code style={{ userSelect: "all" }}>{traceId}</code>
        </div>
      )}
      {searches.length > 0 && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <MetricChip>{decisions.length} retrieved</MetricChip>
          <MetricChip>{decisions.filter((e) => e.payload.allowed).length} permitted</MetricChip>
          <MetricChip>{selected.length} in context</MetricChip>
          <MetricChip>{searches.filter((s) => s.semantic_fallback).length} semantic fallbacks</MetricChip>
          {syncPages > 0 && <MetricChip>Sync pages {syncPages}</MetricChip>}
          {syncRetries > 0 && <MetricChip>Sync retries {syncRetries}</MetricChip>}
          {rateLimits > 0 && <MetricChip>Rate limits {rateLimits}</MetricChip>}
          {searches.some((s) => s.index_built) && <MetricChip>Embedding index built</MetricChip>}
        </div>
      )}

      <section>
        <SectionHeading title="Agent performance" detail="Shared embedding costs appear once under the agent that made the call." />
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {metrics.map((metric) => {
            const color = `var(${AGENT_CSS_VAR[metric.agent]})`;
            return (
              <div
                key={metric.agent}
                style={{
                  border: "1px solid var(--border)", borderRadius: 12, padding: "12px 14px",
                  background: "var(--bg-panel)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 10 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
                    <span style={{ width: 9, height: 9, borderRadius: "50%", background: color, flexShrink: 0 }} />
                    <div style={{ fontSize: 13, fontWeight: 700, color }}>{AGENT_LABELS[metric.agent]}</div>
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "flex-end" }}>
                    <MetricChip>{metric.latency_ms.toFixed(0)} ms</MetricChip>
                    {metric.retrieval ? (
                      <>
                        <MetricChip>{metric.retrieval.tfidf_hits} TF-IDF · {metric.retrieval.semantic_hits} semantic</MetricChip>
                        {metric.retrieval.top_score != null && <MetricChip>Best {metric.retrieval.top_score.toFixed(3)}</MetricChip>}
                        <MetricChip>{metric.retrieval.embedding_tokens} embedding tokens</MetricChip>
                      </>
                    ) : <MetricChip>{metric.tokens.toLocaleString()} chat tokens</MetricChip>}
                    <MetricChip>${metric.cost_usd.toFixed(8)}</MetricChip>
                  </div>
                </div>
                <div style={{ height: 7, overflow: "hidden", borderRadius: 999, background: "var(--bg-subtle)" }}>
                  <div
                    style={{
                      width: `${(metric.latency_ms / maxLatency) * 100}%`, minWidth: metric.latency_ms > 0 ? 4 : 0,
                      height: "100%", borderRadius: 999, background: color, transition: "width 300ms ease",
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function StatBox({ label, value, detail, tone }: { label: string; value: string; detail: string; tone: string }) {
  return (
    <div style={{ position: "relative", overflow: "hidden", border: "1px solid var(--border)", borderRadius: 14, padding: "14px 16px", background: "var(--bg-panel)" }}>
      <div style={{ position: "absolute", inset: "0 auto 0 0", width: 4, background: tone }} />
      <div style={{ fontSize: 11, color: "var(--ink-faint)", fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em" }}>{label}</div>
      <div style={{ fontSize: 21, fontWeight: 700, fontFamily: "var(--font-mono)", marginTop: 5 }}>{value}</div>
      <div style={{ color: "var(--ink-faint)", fontSize: 11.5, marginTop: 3 }}>{detail}</div>
    </div>
  );
}

function MetricChip({ children }: { children: React.ReactNode }) {
  return (
    <span style={{ padding: "4px 7px", borderRadius: 6, background: "var(--bg-subtle)", color: "var(--ink-soft)", fontSize: 11, fontFamily: "var(--font-mono)" }}>
      {children}
    </span>
  );
}

function SectionHeading({ title, detail }: { title: string; detail: string }) {
  return (
    <div style={{ marginBottom: 10 }}>
      <div style={{ fontSize: 13, fontWeight: 700 }}>{title}</div>
      <div style={{ color: "var(--ink-faint)", fontSize: 12, marginTop: 2 }}>{detail}</div>
    </div>
  );
}
