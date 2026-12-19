"""
Token/cost accounting and an in-memory run registry so the /flow page can
fetch a completed run's full trace for replay after the WebSocket closes.
"""
from __future__ import annotations

from collections import deque

from app.config import get_settings
from app.models.schemas import EventType, TraceEvent

settings = get_settings()


def compute_cost(input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = settings.price_input_per_1k, settings.price_output_per_1k
    return round((input_tokens / 1000) * in_rate + (output_tokens / 1000) * out_rate, 6)


class RunRegistry:
    def __init__(self, limit: int = settings.run_history_limit) -> None:
        self._limit = limit
        self._finished: deque[str] = deque()
        self._runs: dict[str, list[TraceEvent]] = {}

    def start(self, run_id: str) -> None:
        self._runs[run_id] = []

    def add(self, run_id: str, event: TraceEvent) -> None:
        self._runs[run_id].append(event)

    def finish(self, run_id: str) -> None:
        self._finished.append(run_id)
        while len(self._finished) > self._limit:
            del self._runs[self._finished.popleft()]

    def get(self, run_id: str) -> list[TraceEvent]:
        return self._runs.get(run_id, [])

    def all_run_ids(self) -> list[str]:
        return list(self._runs.keys())


run_registry = RunRegistry()


def run_metrics(events: list[TraceEvent]) -> dict[str, int | float | bool]:
    """Collect numeric outcomes only. Chat-only counters keep their original meaning."""
    usage = [event.token_usage for event in events if event.token_usage]
    searches = [event.retrieval for event in events if event.retrieval]
    checks = [check for event in events for check in event.guardrails]
    decisions = [event.payload for event in events if event.event_type == EventType.ACCESS_DECISION]
    chat_cost = round(sum(item.cost_usd for item in usage), 6)
    embedding_cost = round(sum(item.embedding_cost_usd for item in searches), 10)
    metrics: dict[str, int | float | bool] = {
        "tokens": sum(item.total_tokens for item in usage),
        "input_tokens": sum(item.input_tokens for item in usage),
        "output_tokens": sum(item.output_tokens for item in usage),
        "cost_usd": chat_cost,
        "sync_pages": sum(item.sync_pages for item in searches),
        "sync_retries": sum(item.sync_retries for item in searches),
        "sync_rate_limits": sum(item.sync_rate_limits for item in searches),
        "embedding_calls": sum(item.embedding_calls for item in searches),
        "embedding_failures": sum(item.embedding_failures for item in searches),
        "embedding_usage_missing": sum(item.embedding_usage_missing for item in searches),
        "embedding_tokens": sum(item.embedding_tokens for item in searches),
        "embedding_cost_usd": embedding_cost,
        "total_cost_usd": round(chat_cost + embedding_cost, 10),
        "semantic_fallbacks": sum(item.semantic_fallback for item in searches),
        "index_built": any(item.index_built for item in searches),
        "tfidf_hits": sum(item.tfidf_hits for item in searches),
        "semantic_hits": sum(item.semantic_hits for item in searches),
        "unavailable_sources": sum(e.payload.get("unavailable") is True for e in events
                                   if e.event_type == EventType.AGENT_COMPLETED),
        "retrieved": len(decisions),
        "allowed": sum(row["allowed"] is True for row in decisions),
        "denied": sum(row["allowed"] is False for row in decisions),
        "context_chunks": sum(row.get("context_position") is not None for row in decisions),
        "guardrails_flagged": sum(not check.passed for check in checks),
    }
    for check in checks:
        if check.check_name in {"prompt_injection_scan", "pii_scan", "query_plan_validation",
                                 "citation_grounding_check", "claim_consistency"}:
            metrics[check.check_name + "_passed"] = check.passed
    return metrics
