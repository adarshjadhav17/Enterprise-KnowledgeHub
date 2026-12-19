"""Worker-local, numeric telemetry. Context follows LangGraph and asyncio.to_thread."""
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from app.config import get_settings
from app.models.schemas import RetrievalMetrics

_current: ContextVar[RetrievalMetrics | None] = ContextVar("retrieval_metrics", default=None)


@contextmanager
def measure_retrieval(stats: RetrievalMetrics) -> Iterator[None]:
    token = _current.set(stats)
    try:
        yield
    finally:
        _current.reset(token)


def record_sync(*, page: bool = False, retry: bool = False, rate_limited: bool = False) -> None:
    stats = _current.get()
    if stats is not None:
        stats.sync_pages += int(page)
        stats.sync_retries += int(retry)
        stats.sync_rate_limits += int(rate_limited)


def record_fallback() -> None:
    stats = _current.get()
    if stats is not None:
        stats.semantic_fallback = True


def record_index_build() -> None:
    stats = _current.get()
    if stats is not None:
        stats.index_built = True


def record_embedding(tokens: int | None, *, failed: bool = False) -> None:
    """Charge the source that made the SDK call. Cache waiters incur no extra cost."""
    stats = _current.get()
    if stats is None:
        return
    stats.embedding_calls += 1
    if failed:
        stats.embedding_failures += 1
    elif type(tokens) is not int or tokens < 0:
        stats.embedding_usage_missing += 1
    else:
        stats.embedding_tokens += tokens
        stats.embedding_cost_usd = round(
            stats.embedding_tokens * get_settings().price_embedding_per_1k / 1000, 10
        )


def record_scores(stats: RetrievalMetrics, results: list[dict]) -> None:
    stats.tfidf_hits = sum(row.get("retrieval_method") == "tfidf" for row in results)
    stats.semantic_hits = sum(row.get("retrieval_method") == "semantic" for row in results)
    scores = [row["score"] for row in results if "score" in row]
    if scores:
        stats.top_score = max(scores)
        stats.mean_score = sum(scores) / len(scores)
