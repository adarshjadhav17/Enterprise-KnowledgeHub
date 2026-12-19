import type { AgentName, TraceEvent } from "./types";

type AgentStatus = "idle" | "active" | "done" | "skipped" | "unavailable" | "failed";

export function agentStatuses(events: TraceEvent[]): Map<AgentName, AgentStatus> {
  const status = new Map<AgentName, AgentStatus>();
  for (const event of events) {
    if (!event.agent) continue;
    switch (event.event_type) {
      case "agent_started":
      case "synthesis_started":
        status.set(event.agent, "active");
        break;
      case "agent_completed":
        if (event.payload.unavailable) status.set(event.agent, "unavailable");
        else if (event.payload.failed) status.set(event.agent, "failed");
        else if (event.payload.skipped || event.message.startsWith("Skipped —")) status.set(event.agent, "skipped");
        else status.set(event.agent, "done");
        break;
      case "guardrail_check":
        if (event.guardrails.some((g) => g.check_name === "query_plan_validation" && !g.passed)) {
          status.set(event.agent, "failed");
        }
        break;
      case "query_understood":
        status.set(event.agent, "done");
        break;
      case "run_completed":
        status.set(event.agent, event.guardrails.some((g) => !g.passed) ? "failed" : "done");
        break;
      case "error":
        status.set(event.agent, "failed");
        break;
    }
  }
  return status;
}

export const statusColors: Partial<Record<AgentStatus, string>> = {
  skipped: "--ink-faint",
  unavailable: "--warning",
  failed: "--danger",
};
