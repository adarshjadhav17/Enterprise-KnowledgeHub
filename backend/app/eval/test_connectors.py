"""Offline checks of provider selection and the MCP boundary."""
import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app.config import Settings
from app.connectors.registry import build_registry
from app.mcp.servers import MCPClient, MCPToolError
from app.models.knowledge import KnowledgeChunk
from app.rag.vector_store import VectorStore
from app.security.guardrails import SOURCE_BY_SERVER


class ConnectorTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.registry = build_registry(Settings(_env_file=None))
        self.chunk = KnowledgeChunk(
            source="notion", document_id="test", chunk_id="test::0", text="Sample",
            title="Policy", department="HR", sensitivity="internal",
            url="https://example.org/policy", score=0.9,
        )

    async def test_all_mock_sources_preserve_ranking_and_metadata(self):
        client = MCPClient(self.registry)
        vector_store = await asyncio.to_thread(VectorStore, semantic_fallback=False)
        with patch.object(VectorStore, "_semantic_scores", return_value=None):
            for server, source in SOURCE_BY_SERVER.items():
                with self.subTest(source=source):
                    query = {
                        "wiki": "production deployment approval process",
                        "notion": "PTO",
                        "slack": "prospect price too high",
                        "sharepoint_pdf": "purchase order approval threshold",
                    }[source]
                    expected = vector_store.search(query, source=source, top_k=2)
                    rows, _ = await client.call(server, "search", {"query": query, "top_k": 2})
                    self.assertTrue(rows)
                    self.assertEqual(rows, expected)
                    self.assertTrue(all(row["source"] == source for row in rows))

    async def test_swap_one_connector_through_agent(self):
        from app.agents import retrieval_agent

        replacement = AsyncMock()
        replacement.search.return_value = [self.chunk]
        self.registry["notion"] = replacement
        with patch.object(retrieval_agent, "mcp_client", MCPClient(self.registry)):
            rows, tools = await retrieval_agent.run_retrieval("notion_mcp", "policy", 1)
        replacement.search.assert_awaited_once_with("policy", 1)
        self.assertEqual(rows, [self.chunk.model_dump(mode="json", exclude_none=True)])
        self.assertEqual(tools[0].mcp_server, "notion_mcp")

    def test_provider_must_be_registered_for_source(self):
        with self.assertRaisesRegex(ValueError, "slack"):
            build_registry(Settings(_env_file=None, slack_provider="unavailable"))

    async def test_invalid_results_are_rejected(self):
        connector = AsyncMock()
        client = MCPClient({"notion": connector})
        missing = self.chunk.model_dump()
        del missing["sensitivity"]
        for rows in ([missing], [self.chunk.model_copy(update={"source": "wiki"})],
                     [self.chunk.model_copy(update={"score": float("nan")})],
                     [self.chunk.model_copy(update={"score": 45.0})],
                     [self.chunk.model_copy(update={"score": -0.01})],
                     [self.chunk, self.chunk]):
            connector.search.return_value = rows
            with self.assertRaises(MCPToolError):
                await client.call("notion_mcp", "search", {"query": "policy", "top_k": 1})

    async def test_duplicates_within_limit_are_rejected(self):
        connector = AsyncMock()
        connector.search.return_value = [self.chunk, self.chunk]
        with self.assertRaisesRegex(MCPToolError, "Duplicate"):
            await MCPClient({"notion": connector}).call(
                "notion_mcp", "search", {"query": "policy", "top_k": 2}
            )

    async def test_tool_policy_cannot_be_bypassed_by_registered_connector(self):
        connector = AsyncMock()
        client = MCPClient({"notion": connector})
        with patch("app.mcp.servers.check_tool_allowlist") as policy:
            policy.return_value.passed = False
            with self.assertRaises(MCPToolError):
                await client.call("notion_mcp", "search", {"query": "policy"})
            policy.assert_called_once_with("notion_mcp", "search")
        connector.search.assert_not_awaited()

    async def test_invalid_requests_never_dispatch(self):
        connector = AsyncMock()
        client = MCPClient({"notion": connector})
        for server, tool, args in [
            ("unknown", "search", {"query": "test"}),
            ("notion_mcp", "write", {"query": "test"}),
            ("notion_mcp", "search", {"query": " "}),
            ("notion_mcp", "search", {"query": "test", "top_k": 0}),
        ]:
            with self.assertRaises(MCPToolError):
                await client.call(server, tool, args)
        connector.search.assert_not_awaited()
