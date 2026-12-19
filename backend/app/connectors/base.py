from collections.abc import Mapping, Sequence
from typing import Protocol

from app.models.knowledge import KnowledgeChunk


class SourceUnavailable(Exception):
    """Transient provider failure. Never use for invalid or unauthorized data."""


class KnowledgeSource(Protocol):
    """Return ranked candidates. Authorization stays in security/rbac.py."""

    async def search(self, query: str, top_k: int) -> Sequence[KnowledgeChunk | Mapping[str, object]]: ...
