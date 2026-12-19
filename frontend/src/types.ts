export type AgentName =
  | "query_understanding_agent"
  | "wiki_agent"
  | "notion_agent"
  | "slack_agent"
  | "pdf_agent"
  | "permission_agent"
  | "synthesis_agent";

export type EventType =
  | "run_started"
  | "query_understood"
  | "agent_started"
  | "agent_tool_call"
  | "agent_message"
  | "agent_completed"
  | "guardrail_check"
  | "access_decision"
  | "synthesis_started"
  | "run_completed"
  | "error";

export type Sensitivity = "public" | "internal" | "confidential";

export interface UserProfile {
  user_id: string;
  display_name: string;
  department: string;
  role: string;
  clearance: Sensitivity;
}

export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: number;
}

export interface GuardrailResult {
  check_name: string;
  passed: boolean;
  detail: string;
}

export interface ToolCallRecord {
  tool_name: string;
  mcp_server: string;
  input: Record<string, unknown>;
  output_preview: string;
  latency_ms: number;
}

export interface RetrievalMetrics {
  sync_pages?: number;
  sync_retries?: number;
  sync_rate_limits?: number;
  semantic_fallback: boolean;
  index_built: boolean;
  embedding_calls: number;
  embedding_failures: number;
  embedding_tokens: number;
  embedding_usage_missing: number;
  embedding_cost_usd: number;
  tfidf_hits: number;
  semantic_hits: number;
  top_score?: number | null;
  mean_score?: number | null;
}

export interface TracePayload extends Record<string, unknown> {
  langsmith_trace_id?: string;
  skipped?: boolean;
  failed?: boolean;
  unavailable?: boolean;
  score?: number | null;
  retrieval_method?: "tfidf" | "semantic" | "connector";
  rank?: number;
  context_position?: number | null;
}

export interface TraceEvent {
  event_type: EventType;
  run_id: string;
  agent?: AgentName | null;
  from_agent?: AgentName | null;
  to_agent?: AgentName | null;
  timestamp: string;
  latency_ms?: number | null;
  token_usage?: TokenUsage | null;
  retrieval?: RetrievalMetrics | null;
  guardrails: GuardrailResult[];
  tool_calls: ToolCallRecord[];
  model?: string | null;
  skill?: string | null;
  message: string;
  payload: TracePayload;
}

export interface FinalAnswer {
  answer: string;
  citation_chunk_ids: string[];
  confidence: number;
}

export const AGENT_LABELS: Record<AgentName, string> = {
  query_understanding_agent: "Query Understanding",
  wiki_agent: "Wiki Agent",
  notion_agent: "Notion Agent",
  slack_agent: "Slack Agent",
  pdf_agent: "SharePoint PDF Agent",
  permission_agent: "Permission Agent",
  synthesis_agent: "Synthesis Agent",
};

export const AGENT_CSS_VAR: Record<AgentName, string> = {
  query_understanding_agent: "--query",
  wiki_agent: "--wiki",
  notion_agent: "--notion",
  slack_agent: "--slack",
  pdf_agent: "--pdf",
  permission_agent: "--permission",
  synthesis_agent: "--synthesis",
};
