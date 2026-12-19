"""Run a source search through MCP and record its timing for Answer Journey."""
from __future__ import annotations

from app.mcp.servers import mcp_client
from app.models.schemas import ToolCallRecord


async def run_retrieval(server: str, query: str, top_k: int) -> tuple[list[dict], list[ToolCallRecord]]:
    results, latency_ms = await mcp_client.call(server, "search", {"query": query, "top_k": top_k})
    tool_call = ToolCallRecord(
        tool_name="search", mcp_server=server,
        input={"query": query, "top_k": top_k},
        output_preview=f"{len(results)} chunk(s) found",
        latency_ms=latency_ms,
    )
    return results, [tool_call]
