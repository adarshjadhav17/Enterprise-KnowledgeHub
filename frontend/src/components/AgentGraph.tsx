import { agentStatuses, statusColors } from "../agentStatus";
import type { AgentName, TraceEvent } from "../types";
import { AGENT_CSS_VAR, AGENT_LABELS } from "../types";

interface NodePos { x: number; y: number; }

const POSITIONS: Record<AgentName, NodePos> = {
  query_understanding_agent: { x: 400, y: 40 },
  wiki_agent: { x: 120, y: 160 },
  notion_agent: { x: 290, y: 160 },
  slack_agent: { x: 460, y: 160 },
  pdf_agent: { x: 630, y: 160 },
  permission_agent: { x: 400, y: 280 },
  synthesis_agent: { x: 400, y: 380 },
};

const EDGES: [AgentName, AgentName][] = [
  ["query_understanding_agent", "wiki_agent"],
  ["query_understanding_agent", "notion_agent"],
  ["query_understanding_agent", "slack_agent"],
  ["query_understanding_agent", "pdf_agent"],
  ["wiki_agent", "permission_agent"],
  ["notion_agent", "permission_agent"],
  ["slack_agent", "permission_agent"],
  ["pdf_agent", "permission_agent"],
  ["permission_agent", "synthesis_agent"],
];

const SOURCE_AGENTS = new Set<AgentName>([
  "wiki_agent", "notion_agent", "slack_agent", "pdf_agent",
]);

function edgeKey(a: AgentName, b: AgentName) { return `${a}->${b}`; }

export default function AgentGraph({ events }: { events: TraceEvent[] }) {
  const traveledEdges = new Set(
    events
      .filter((e) => e.event_type === "agent_message" && e.from_agent && e.to_agent)
      .map((e) => edgeKey(e.from_agent as AgentName, e.to_agent as AgentName))
  );
  const statuses = agentStatuses(events);
  const agentColor = (agent: AgentName) => {
    const state = statuses.get(agent) ?? "idle";
    const color = statusColors[state] ??
      (SOURCE_AGENTS.has(agent) && state === "done" ? "--success" : AGENT_CSS_VAR[agent]);
    return `var(${color})`;
  };

  return (
    <svg viewBox="0 0 760 420" width="100%" style={{ maxWidth: 760 }}>
      {EDGES.map(([from, to]) => {
        const p1 = POSITIONS[from];
        const p2 = POSITIONS[to];
        const traveled = traveledEdges.has(edgeKey(from, to));
        const sourceAgent = SOURCE_AGENTS.has(from) ? from : SOURCE_AGENTS.has(to) ? to : null;
        const stroke = traveled ? agentColor(sourceAgent ?? to) : "var(--border)";
        return (
          <line
            key={edgeKey(from, to)} x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y}
            stroke={stroke}
            strokeWidth={traveled ? 2.5 : 1.5}
            strokeDasharray={traveled ? undefined : "4 4"}
            style={{ transition: "all 300ms ease" }}
          />
        );
      })}

      {(Object.keys(POSITIONS) as AgentName[]).map((agent) => {
        const pos = POSITIONS[agent];
        const color = agentColor(agent);
        const status = statuses.get(agent) ?? "idle";
        const done = status !== "idle" && status !== "active";
        const symbol = status === "skipped" ? "–" : status === "unavailable" ? "!" : status === "failed" ? "×" : "✓";
        const active = status === "active";
        return (
          <g key={agent} transform={`translate(${pos.x}, ${pos.y})`}>
            {active && (
              <circle r={30} fill="none" stroke={color} strokeWidth={2} opacity={0.5}>
                <animate attributeName="r" values="22;36;22" dur="1.6s" repeatCount="indefinite" />
                <animate attributeName="opacity" values="0.5;0;0.5" dur="1.6s" repeatCount="indefinite" />
              </circle>
            )}
            <circle r={24} fill={done || active ? color : "var(--bg)"} stroke={color} strokeWidth={2} />
            {done && <text textAnchor="middle" y={5} fontSize={14} fill="white" fontWeight={700}>{symbol}</text>}
            <text textAnchor="middle" y={40} fontSize={11} fontWeight={600} fill="var(--ink)" fontFamily="var(--font-body)">
              {AGENT_LABELS[agent]}
            </text>
          </g>
        );
      })}
      <g transform="translate(20, 395)" fontFamily="var(--font-body)" fontSize={11}>
        <circle cx={6} cy={0} r={5} fill="var(--success)" />
        <text x={16} y={4} fill="var(--ink-soft)">Source searched</text>
        <circle cx={126} cy={0} r={5} fill="var(--ink-faint)" />
        <text x={136} y={4} fill="var(--ink-soft)">Source skipped</text>
        <circle cx={246} cy={0} r={5} fill="var(--warning)" />
        <text x={256} y={4} fill="var(--ink-soft)">Unavailable</text>
        <circle cx={350} cy={0} r={5} fill="var(--danger)" />
        <text x={360} y={4} fill="var(--ink-soft)">Failed</text>
      </g>
    </svg>
  );
}
