"""Queue one sanitized LangSmith trace for each graph run and its agents."""
import logging
import math
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import lru_cache
from uuid import UUID, uuid4

from langsmith import Client

from app.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def _client() -> Client | None:
    settings = get_settings()
    if not settings.langsmith_metrics_enabled:
        return None
    key = settings.langsmith_api_key.get_secret_value().strip()
    if not key:
        logger.warning("LangSmith metrics inactive because LANGSMITH_API_KEY is missing.")
        return None
    return Client(api_url=settings.langsmith_endpoint, api_key=key, auto_batch_tracing=True)


_parent: ContextVar[tuple[UUID, str] | None] = ContextVar("search_trace", default=None)


@contextmanager
def trace_metrics(name: str, *, root: bool = False, root_id: UUID | None = None) -> Iterator[dict[str, float | bool]]:
    """Keep parallel agents under their own request. Never serialize graph state."""
    metrics: dict[str, float | bool] = {}
    parent = None if root else _parent.get()
    if not root and parent is None:
        yield metrics
        return

    start = datetime.now(timezone.utc)
    span_id = root_id if root and root_id is not None else uuid4()
    trace_id = parent[0] if parent else span_id
    order = start.strftime("%Y%m%dT%H%M%S%fZ") + str(span_id)
    if parent:
        order = parent[1] + "." + order
    token = _parent.set((span_id, order)) if root else None
    failed = True
    try:
        yield metrics
        failed = False
    finally:
        if token is not None:
            _parent.reset(token)
        end = datetime.now(timezone.utc)
        metrics.setdefault("duration_ms", (end - start).total_seconds() * 1000)
        try:
            client = _client()
            if client is not None:
                # Only scalar measurements may leave the application.
                outputs = {key: value for key, value in metrics.items()
                           if type(value) in (bool, int, float) and math.isfinite(value)}
                client.create_run(
                    name=name, run_type="chain", inputs={}, outputs=outputs,
                    project_name=get_settings().langsmith_project,
                    id=span_id, trace_id=trace_id,
                    extra={"metadata": {"local_run_id": f"run-{trace_id.hex[:12]}"}} if parent or root_id else {},
                    parent_run_id=parent[0] if parent else None, dotted_order=order,
                    start_time=start, end_time=end,
                    error="Execution failed" if failed else None,
                )
        except Exception as exc:
            logger.warning("Could not queue LangSmith metrics (%s)", type(exc).__name__)
