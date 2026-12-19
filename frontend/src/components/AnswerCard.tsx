import type { FinalAnswer, TraceEvent } from "../types";

interface CitationInfo {
  chunk_id: string;
  number: number;
  title: string;
  source: string;
}

function buildCitations(answer: FinalAnswer, events: TraceEvent[]): CitationInfo[] {
  const byId = new Map<string, CitationInfo>();
  let permittedPosition = 0;
  for (const e of events) {
    if (e.event_type !== "access_decision") continue;
    const p = e.payload;
    if (p.allowed && p.context_position !== null) {
      permittedPosition += 1;
      byId.set(p.chunk_id as string, {
        chunk_id: p.chunk_id as string, number: p.context_position ?? permittedPosition, title: p.title as string,
        source: p.source as string,
      });
    }
  }
  return answer.citation_chunk_ids
    .map((id) => byId.get(id))
    .filter((c): c is CitationInfo => !!c);
}

const CONFIDENCE_COLOR = (c: number) =>
  c >= 0.75 ? "var(--synthesis)" : c >= 0.45 ? "var(--warning)" : "var(--permission)";

export default function AnswerCard({ answer, events }: { answer: FinalAnswer; events: TraceEvent[] }) {
  const citations = buildCitations(answer, events);
  const local = events.some((e) => e.event_type === "run_completed" && e.model === "local");

  return (
    <div
      style={{
        border: "1px solid var(--border)", borderRadius: "var(--radius-lg)",
        boxShadow: "var(--shadow-soft)",
        padding: 20, background: "var(--bg-panel)", display: "flex", flexDirection: "column", gap: 16,
      }}
    >
      <p style={{ margin: 0, fontSize: 15, lineHeight: 1.6, whiteSpace: "pre-line" }}>{answer.answer}</p>

      {citations.length > 0 && (
        <div>
          <div style={{ fontSize: 12, fontWeight: 700, color: "var(--synthesis)", textTransform: "uppercase", marginBottom: 8 }}>
            Sources
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {citations.map((c) => (
              <div
                key={c.chunk_id}
                style={{
                  display: "flex", gap: 10, padding: "8px 10px", borderRadius: 8,
                  border: "1px solid var(--border)", color: "var(--ink)", fontSize: 13,
                }}
              >
                <span style={{ color: "var(--ink-faint)", fontWeight: 700 }}>[{c.number}]</span>
                <div>
                  <div style={{ fontWeight: 600 }}>{c.title}</div>
                  <div style={{ color: "var(--ink-faint)", fontSize: 11.5, textTransform: "uppercase" }}>{c.source}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {local ? (
        <span style={{ fontSize: 12.5, color: "var(--ink-soft)" }}>
          Local demo · Source excerpts only · No model calls
        </span>
      ) : (
        <span style={{ fontSize: 12.5, color: "var(--ink-soft)" }}>
          <span style={{ display: "inline-block", width: 8, height: 8, borderRadius: "50%",
            marginRight: 8, background: CONFIDENCE_COLOR(answer.confidence) }} />
          Confidence: <strong>{Math.round(answer.confidence * 100)}%</strong>
        </span>
      )}

    </div>
  );
}
