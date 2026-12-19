import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import type { TraceEvent } from "../types";
import AgentGraph from "../components/AgentGraph";
import MetricsPanel from "../components/MetricsPanel";
import SecurityPanel from "../components/SecurityPanel";
import EventTimeline from "../components/EventTimeline";
import { API_BASE_URL } from "../config";

type Tab = "graph" | "metrics" | "security" | "timeline";

export default function Flow() {
  const [searchParams] = useSearchParams();
  const [runIds, setRunIds] = useState<string[]>([]);
  const [selectedRun, setSelectedRun] = useState<string | null>(searchParams.get("run"));
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [tab, setTab] = useState<Tab>("graph");
  const [loading, setLoading] = useState(false);

  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API_BASE_URL}/api/flow/runs`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (!Array.isArray(data.run_ids) || !data.run_ids.every((id: unknown) => typeof id === "string")) {
          throw new Error();
        }
        if (controller.signal.aborted) return;
        const ids: string[] = data.run_ids;
        setRunIds(ids);
        setSelectedRun((current) => current || ids[ids.length - 1] || null);
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoadError("Couldn’t load the list of runs.");
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!selectedRun) return;
    const controller = new AbortController();
    setLoading(true);
    setLoadError(null);
    fetch(`${API_BASE_URL}/api/flow/runs/${encodeURIComponent(selectedRun)}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (!Array.isArray(data.events)) throw new Error();
        if (!controller.signal.aborted) setEvents(data.events);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setEvents([]);
        setLoadError("This trace is unavailable. Select another run or ask a new question.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [selectedRun]);

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", padding: "20px 28px", overflow: "hidden" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexShrink: 0, flexWrap: "wrap", gap: 12 }}>
        <div>
          <h1 style={{ fontFamily: "var(--font-display)", fontSize: 22, margin: 0 }}>Answer Journey</h1>
        </div>
        <select
          value={selectedRun ?? ""}
          onChange={(e) => setSelectedRun(e.target.value)}
          style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid var(--border-strong)", fontSize: 13, fontFamily: "var(--font-mono)" }}
        >
          {runIds.length === 0 && <option value="">No runs yet — ask a question first</option>}
          {runIds.map((id) => (
            <option key={id} value={id}>{id}</option>
          ))}
        </select>
      </div>

      <div style={{ display: "flex", gap: 4, marginTop: 16, flexShrink: 0, borderBottom: "1px solid var(--border)" }}>
        {(["graph", "metrics", "security", "timeline"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{
              padding: "8px 16px", border: "none",
              borderBottom: tab === t ? "2px solid var(--accent)" : "2px solid transparent",
              background: "transparent", fontWeight: 600, fontSize: 13.5,
              color: tab === t ? "var(--accent-ink)" : "var(--ink-soft)",
              cursor: "pointer", textTransform: "capitalize",
            }}
          >
            {t === "graph" ? "Agent Graph" : t === "security" ? "Security & Access" : t}
          </button>
        ))}
      </div>

      <div className="scrollbar-thin" style={{ flex: 1, overflowY: "auto", marginTop: 16 }}>
        {loading && <p style={{ color: "var(--ink-faint)", fontSize: 13 }}>Loading trace…</p>}
        {loadError && <p role="alert">{loadError}</p>}
        {!loading && !loadError && events.length === 0 && (
          <p style={{ color: "var(--ink-faint)", fontSize: 13 }}>
            No trace to show yet. Go to the Ask tab and ask a question first.
          </p>
        )}
        {!loading && events.length > 0 && (
          <>
            {tab === "graph" && (
              <div style={{ display: "flex", justifyContent: "center", paddingTop: 12 }}>
                <AgentGraph events={events} />
              </div>
            )}
            {tab === "metrics" && <MetricsPanel events={events} />}
            {tab === "security" && <SecurityPanel events={events} />}
            {tab === "timeline" && <EventTimeline events={events} />}
          </>
        )}
      </div>
    </div>
  );
}
