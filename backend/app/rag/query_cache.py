"""One embedding per provider and query within a single graph invocation."""
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock

import numpy as np

from app.rag.embeddings import EmbeddingProvider


class _QueryCache:
    def __init__(self) -> None:
        self.lock = Lock()
        self.vectors: dict[tuple[EmbeddingProvider, str | None], Future[np.ndarray]] = {}


_current: ContextVar[_QueryCache | None] = ContextVar("query_embeddings", default=None)


@contextmanager
def query_scope() -> Iterator[None]:
    # LangGraph tasks and asyncio.to_thread inherit the same request context.
    token = _current.set(_QueryCache())
    try:
        yield
    finally:
        _current.reset(token)


def embed_query(provider: EmbeddingProvider, query: str) -> np.ndarray:
    return shared_embedding(provider, query, lambda: provider.embed([query])[0])


def shared_embedding(
    provider: EmbeddingProvider, query: str | None, compute: Callable[[], np.ndarray]
) -> np.ndarray:
    """Share a single attempt in this run. None identifies the corpus index."""
    cache = _current.get()
    if cache is None:
        return compute()

    key = (provider, query)
    with cache.lock:
        future = cache.vectors.get(key)
        owner = future is None
        if future is None:
            future = Future()
            cache.vectors[key] = future

    # Only the first worker calls the provider. Waiters share failures too.
    if owner:
        try:
            future.set_result(compute())
        except BaseException as exc:
            future.set_exception(exc)
            raise
    return future.result()
