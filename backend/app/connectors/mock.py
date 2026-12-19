import asyncio
from dataclasses import dataclass
from threading import Lock

from openai import APIConnectionError, InternalServerError, RateLimitError

from app.connectors.base import SourceUnavailable
from app.models.knowledge import Source
from app.rag.vector_store import VectorStore


class MockIndex:
    """All mock sources in a registry share one lazily built index."""

    def __init__(self, *, semantic_fallback: bool = True) -> None:
        self._semantic_fallback = semantic_fallback
        self._lock = Lock()
        self._store: VectorStore | None = None

    def get(self) -> VectorStore:
        with self._lock:
            if self._store is None:
                self._store = VectorStore(semantic_fallback=self._semantic_fallback)
            return self._store


@dataclass(frozen=True)
class MockConnector:
    source: Source
    index: MockIndex

    def _search(self, query: str, top_k: int) -> list[dict]:
        return self.index.get().search(query, source=self.source, top_k=top_k)

    async def search(self, query: str, top_k: int) -> list[dict]:
        # Index building and the fallback SDK are synchronous. MCP validates rows.
        try:
            return await asyncio.to_thread(self._search, query, top_k)
        except (APIConnectionError, InternalServerError, RateLimitError) as exc:
            raise SourceUnavailable("Embedding service unavailable") from exc
