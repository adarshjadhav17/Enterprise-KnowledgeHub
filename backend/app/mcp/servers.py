"""MCP-style search tools backed by independently configured connectors."""
import time
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from app.config import get_settings
from app.connectors.base import KnowledgeSource
from app.connectors.registry import build_registry
from app.models.knowledge import KnowledgeChunk, Source, require_unique_chunks
from app.security.guardrails import SOURCE_BY_SERVER, check_tool_allowlist

_chunks = TypeAdapter(list[KnowledgeChunk])


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    query: str = Field(pattern=r"\S")
    top_k: int = Field(gt=0, default_factory=lambda: get_settings().top_k_per_source,
                       validate_default=True)


class MCPToolError(Exception):
    pass


class MCPClient:
    def __init__(self, registry: Mapping[Source, KnowledgeSource] | None = None) -> None:
        self._registry = build_registry(get_settings()) if registry is None else dict(registry)

    async def call(self, server: str, tool: str,
                   args: dict[str, Any] | None = None) -> tuple[list[dict], float]:
        start = time.perf_counter()
        if not check_tool_allowlist(server, tool).passed:
            raise MCPToolError(f"Unknown MCP tool: {server}.{tool}")

        source = SOURCE_BY_SERVER[server]
        connector = self._registry.get(source)
        if connector is None:
            raise MCPToolError(f"No connector configured for {source}")
        try:
            request = SearchArgs.model_validate(args)
        except ValidationError:
            raise MCPToolError("Invalid search arguments") from None
        try:
            rows = await connector.search(request.query, request.top_k)
            chunks = _chunks.validate_python(rows)
        except ValidationError:
            raise MCPToolError(f"Invalid search results from {source}") from None
        if len(chunks) > request.top_k or any(c.source != source for c in chunks):
            raise MCPToolError(f"Unexpected source or result count from {source}")

        # Preserve the dictionary contract used by RBAC, synthesis and local traces.
        results = [chunk.model_dump(mode="json", exclude_none=True) for chunk in chunks]
        try:
            require_unique_chunks(results)
        except ValueError as exc:
            raise MCPToolError(f"Duplicate chunk IDs from {source}") from exc
        return results, (time.perf_counter() - start) * 1000


mcp_client = MCPClient()
