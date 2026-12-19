"""Pull ordered changes into an in-memory, source-local lexical index."""
from __future__ import annotations

import asyncio
import math
from collections.abc import Awaitable, Callable, Mapping
from time import monotonic
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, field_validator

from app.config import get_settings
from app.connectors.base import SourceUnavailable
from app.connectors.permissions import Identifier, SourcePolicy
from app.models.knowledge import NonEmpty, Source
from app.observability.retrieval import record_sync
from app.rag.vector_store import VectorStore


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True,
                              revalidate_instances="always")


class Upsert(_Record):
    action: Literal["upsert"]
    document_id: Identifier
    title: NonEmpty
    content: NonEmpty = Field(repr=False)
    url: HttpUrl
    policy: Identifier

    @field_validator("url")
    @classmethod
    def safe_link(cls, url: HttpUrl) -> HttpUrl:
        if url.scheme != "https" or url.username or url.password or url.query or url.fragment:
            raise ValueError("Expected a credential-free canonical HTTPS link")
        return url


class Delete(_Record):
    action: Literal["delete"]
    document_id: Identifier


class ChangePage(_Record):
    source: Source
    changes: tuple[Annotated[Upsert | Delete, Field(discriminator="action")], ...]
    cursor: str = Field(min_length=1, pattern=r"\S", repr=False)
    more: bool = Field(strict=True)


class ChangeFeed(Protocol):
    async def fetch(self, cursor: str | None, token: SecretStr) -> ChangePage | Mapping[str, object]:
        """Return an ordered page, including permission-only changes and removals."""
        ...


TokenProvider = Callable[[], Awaitable[SecretStr]]


class RateLimited(SourceUnavailable):
    def __init__(self, retry_after: float):
        if not math.isfinite(retry_after) or retry_after < 0:
            raise ValueError("Invalid retry interval")
        self.retry_after = retry_after
        super().__init__("Source rate limited")


class SyncOptions(_Record):
    attempts: int = Field(default_factory=lambda: 1 + get_settings().sync_max_retries, strict=True, ge=1, le=5)
    timeout_seconds: float = Field(default_factory=lambda: get_settings().sync_timeout_seconds, gt=0, le=60)
    max_pages: int = Field(default=100, strict=True, ge=1, le=1000)
    max_wait_seconds: float = Field(default=2, ge=0, le=30)


class SyncConnector:
    """One instance per source and workspace. A failed refresh serves no stale documents."""

    def __init__(
        self, source: Source, feed: ChangeFeed, token_provider: TokenProvider,
        policies: Mapping[str, SourcePolicy], *, options: SyncOptions | None = None,
    ):
        self.source = source
        self._feed = feed
        self._token_provider = token_provider
        self._policies = {name: SourcePolicy.model_validate(policy) for name, policy in policies.items()}
        self._options = options or SyncOptions()
        self._cursor: str | None = None
        self._documents: dict[str, Upsert] = {}
        self._index: VectorStore | None = None
        self._lock = asyncio.Lock()
        self._resume_at = 0.0

    async def _fetch(self, cursor: str | None) -> ChangePage:
        attempt = 0
        while True:
            if monotonic() < self._resume_at:
                raise SourceUnavailable("Source rate limited")
            try:
                async with asyncio.timeout(self._options.timeout_seconds):
                    token = await self._token_provider()
                    if not isinstance(token, SecretStr) or not token.get_secret_value().strip():
                        raise ValueError("Missing source credential")
                    raw = await self._feed.fetch(cursor, token)
                page = ChangePage.model_validate(raw)
                record_sync(page=True)
                return page
            except RateLimited as exc:
                record_sync(rate_limited=True)
                delay = exc.retry_after
                self._resume_at = monotonic() + delay
            except (SourceUnavailable, TimeoutError, ConnectionError):
                delay = 0.25 * 2**attempt
            attempt += 1
            if attempt >= self._options.attempts or delay > self._options.max_wait_seconds:
                raise SourceUnavailable("Source refresh unavailable")
            record_sync(retry=True)
            await asyncio.sleep(delay)

    def _normalize(self, document: Upsert) -> dict:
        policy = self._policies[document.policy]
        return {
            "id": f"{self.source}:{document.document_id}", "source": self.source,
            "title": document.title, "content": document.content, "url": str(document.url),
            **policy.model_dump(),
        }

    async def _refresh(self) -> None:
        staged = self._documents.copy()
        cursor = self._cursor
        seen = {cursor}
        for _ in range(self._options.max_pages):
            page = await self._fetch(cursor)
            if page.source != self.source:
                raise ValueError("Change page belongs to a different source")
            if page.cursor in seen and (page.more or page.changes or page.cursor != cursor):
                raise ValueError("Source cursor failed to advance")
            for change in page.changes:
                if isinstance(change, Delete):
                    staged.pop(change.document_id, None)
                else:
                    if change.policy not in self._policies:
                        raise ValueError("Unmapped source permission")
                    staged[change.document_id] = change
            cursor = page.cursor
            seen.add(cursor)
            if not page.more:
                break
        else:
            raise SourceUnavailable("Source pagination limit exceeded")

        # Publish only once the entire delta and replacement index are valid.
        if staged != self._documents:
            documents = [self._normalize(doc) for doc in staged.values()]
            self._index = await asyncio.to_thread(VectorStore, documents=documents, semantic_fallback=False)
        self._documents, self._cursor = staged, cursor

    async def search(self, query: str, top_k: int) -> list[dict]:
        async with self._lock:
            await self._refresh()
            if self._index is None:
                return []
            return await asyncio.to_thread(self._index.search, query, self.source, top_k)
