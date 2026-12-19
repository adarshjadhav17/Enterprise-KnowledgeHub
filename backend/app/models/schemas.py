"""
Shared data contracts between the orchestrator, agents, WebSocket layer, and
the frontend. TraceEvent is the atomic unit streamed to the /flow page.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentName(str, Enum):
    QUERY_UNDERSTANDING = "query_understanding_agent"
    WIKI = "wiki_agent"
    NOTION = "notion_agent"
    SLACK = "slack_agent"
    PDF = "pdf_agent"
    PERMISSION = "permission_agent"
    SYNTHESIS = "synthesis_agent"


class EventType(str, Enum):
    RUN_STARTED = "run_started"
    QUERY_UNDERSTOOD = "query_understood"
    AGENT_STARTED = "agent_started"
    AGENT_TOOL_CALL = "agent_tool_call"
    AGENT_MESSAGE = "agent_message"
    AGENT_COMPLETED = "agent_completed"
    GUARDRAIL_CHECK = "guardrail_check"
    ACCESS_DECISION = "access_decision"
    SYNTHESIS_STARTED = "synthesis_started"
    RUN_COMPLETED = "run_completed"
    ERROR = "error"


class Sensitivity(str, Enum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"


class UserProfile(BaseModel):
    user_id: str
    display_name: str
    department: str
    role: str
    clearance: Sensitivity


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0


class RetrievalMetrics(BaseModel):
    sync_pages: int = 0
    sync_retries: int = 0
    sync_rate_limits: int = 0
    semantic_fallback: bool = False
    index_built: bool = False
    embedding_calls: int = 0
    embedding_failures: int = 0
    embedding_tokens: int = 0
    embedding_usage_missing: int = 0
    embedding_cost_usd: float = 0.0
    tfidf_hits: int = 0
    semantic_hits: int = 0
    top_score: float | None = None
    mean_score: float | None = None


class GuardrailResult(BaseModel):
    check_name: str
    passed: bool
    detail: str = ""


class ToolCallRecord(BaseModel):
    tool_name: str
    mcp_server: str
    input: dict[str, Any] = Field(default_factory=dict)
    output_preview: str = ""
    latency_ms: float = 0.0


class TraceEvent(BaseModel):
    event_type: EventType
    run_id: str
    agent: Optional[AgentName] = None
    from_agent: Optional[AgentName] = None
    to_agent: Optional[AgentName] = None
    timestamp: str = Field(default_factory=_now)
    latency_ms: Optional[float] = None
    token_usage: Optional[TokenUsage] = None
    retrieval: RetrievalMetrics | None = None
    guardrails: list[GuardrailResult] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    model: Optional[str] = None
    skill: Optional[str] = None
    message: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
