"""Exercise real graph dispatch and indexing without remote services."""
import asyncio
from threading import Barrier
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

import numpy as np

from app.agents import retrieval_agent
from app.connectors.base import SourceUnavailable
from app.connectors.registry import build_registry
from app.config import get_settings
from app.data.synthetic_data import get_synthetic_users
from app.eval.eval_runner import _evaluate_retrieval
from app.mcp.servers import MCPClient
from app.models.schemas import TokenUsage
from app.observability import langsmith_metrics
from app.orchestrator import graph
from app.rag.vector_store import VectorStore


class ParallelTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.user = get_synthetic_users()[0]
        self.emit = AsyncMock()
        self.plan = {}
        self.enterContext(patch.object(langsmith_metrics, "_client", return_value=None))
        self.enterContext(patch.object(graph, "run_query_understanding",
                                      return_value=(self.plan, TokenUsage(), 0, "test")))
        self.synthesis = self.enterContext(patch.object(
            graph, "run_synthesis", return_value=({}, TokenUsage(), 0, "test")
        ))

    async def run_graph(self):
        return await graph.run_orchestration("zzznomatchxyz", self.user, self.emit)

    async def test_four_workers_share_embeddings_only_within_one_run(self):
        # No worker can pass the barrier unless all four searches overlap.
        barrier = Barrier(4, timeout=5)
        original = VectorStore.search

        def synchronized(store, *args, **kwargs):
            barrier.wait()
            return original(store, *args, **kwargs)

        semantic = Mock()
        semantic.embed.side_effect = lambda texts: np.ones((len(texts), 2))
        with (
            patch("app.rag.vector_store.get_openai_provider", return_value=semantic) as provider,
            patch.object(VectorStore, "search", synchronized),
            patch("app.connectors.mock.VectorStore", wraps=VectorStore) as constructor,
        ):
            registry = build_registry(get_settings())
            constructor.assert_not_called()
            with patch.object(retrieval_agent, "mcp_client", MCPClient(registry)):
                await self.run_graph()
                await asyncio.gather(self.run_graph(), self.run_graph())
            constructor.assert_called_once()
            provider.assert_called_once()
            semantic.fit.assert_called_once()
        batches = [len(call.args[0]) for call in semantic.embed.call_args_list]
        self.assertEqual(sum(size > 1 for size in batches), 1)
        self.assertEqual(batches.count(1), 3)
        self.assertEqual(self.synthesis.await_count, 3)
        for call in self.synthesis.await_args_list:
            self.assertTrue(call.args[1])
            self.assertTrue(all(chunk["allowed"] for chunk in call.args[1]))

    async def test_offline_evaluation_avoids_remote_providers(self):
        with patch("app.rag.vector_store.get_openai_provider") as provider:
            results = await _evaluate_retrieval()
            provider.assert_not_called()
        self.assertTrue(results and all(result["passed"] for result in results))

    async def test_cross_source_collision_stops_before_synthesis(self):
        async def duplicate(server, query, top_k):
            return [{"chunk_id": "shared", "source": server}], []

        with patch.object(graph, "run_retrieval", duplicate):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                await self.run_graph()
        self.synthesis.assert_not_awaited()

    async def test_outage_is_visible_and_only_successful_sources_continue(self):
        async def search(server, query, top_k):
            if server == "wiki_mcp":
                raise SourceUnavailable("private provider message")
            return [], []

        self.plan["sources_to_search"] = ["wiki", "notion"]
        with patch.object(graph, "run_retrieval", search):
            _, state = await self.run_graph()
            self.assertEqual(state["unavailable_sources"], ["wiki"])
            self.assertTrue(any(c.args[0].payload.get("unavailable") for c in self.emit.await_args_list))
            self.assertNotIn("private provider message", str(self.emit.await_args_list))
            self.plan["sources_to_search"] = ["wiki"]
            with self.assertRaisesRegex(SourceUnavailable, "All selected"):
                await self.run_graph()
        self.synthesis.assert_awaited_once()

    async def test_failed_index_is_shared_then_retried_next_request(self):
        semantic = Mock()
        semantic.embed.side_effect = SourceUnavailable("offline")
        client = MCPClient(build_registry(get_settings()))
        with (
            patch("app.rag.vector_store.get_openai_provider", return_value=semantic),
            patch.object(retrieval_agent, "mcp_client", client),
        ):
            with self.assertRaisesRegex(SourceUnavailable, "All selected"):
                await self.run_graph()
            semantic.embed.assert_called_once()
            semantic.embed.side_effect = lambda texts: np.ones((len(texts), 2))
            await self.run_graph()
            self.assertEqual(semantic.embed.call_count, 3)
        self.synthesis.assert_awaited_once()

    async def test_skipped_and_failed_are_distinct(self):
        self.plan["sources_to_search"] = ["notion"]
        with patch.object(graph, "run_retrieval", side_effect=ValueError("private")):
            with self.assertRaises(ValueError):
                await self.run_graph()
        events = [call.args[0] for call in self.emit.await_args_list]
        self.assertEqual(sum(bool(e.payload.get("skipped")) for e in events), 3)
        self.assertEqual(sum(bool(e.payload.get("failed")) for e in events), 1)
        self.assertNotIn("private", str(events))
