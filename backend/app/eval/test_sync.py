"""Integration tests of the sync boundary using only synthetic changes."""
import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from pydantic import SecretStr, ValidationError

from app.agents import retrieval_agent
from app.agents.permission_agent import run_permission_check
from app.config import Settings
from app.connectors.base import SourceUnavailable
from app.connectors.registry import build_registry
from app.connectors.permissions import SourcePolicy
from app.connectors.sync import RateLimited, SyncConnector, SyncOptions
from app.data.synthetic_data import get_synthetic_users
from app.mcp.servers import MCPClient, MCPToolError
from app.models.schemas import RetrievalMetrics, TokenUsage, UserProfile
from app.observability.retrieval import measure_retrieval
from app.observability import langsmith_metrics
from app.orchestrator import graph
from app.security.guardrails import SOURCE_BY_SERVER

POLICIES = {
    "team": SourcePolicy(department="HR", sensitivity="public", reader_ids=("u-new-hire",)),
    "private": SourcePolicy(department="HR", sensitivity="public", reader_ids=()),
    "staff": SourcePolicy(department="HR", sensitivity="internal", reader_ids=("u-new-hire",)),
}


def upsert(key="doc", **changes):
    return {
        "action": "upsert", "document_id": key, "policy": "team",
        "title": "Atlas guide", "content": "Atlas onboarding checklist.",
        "url": "https://example.org/atlas", **changes,
    }


def page(cursor, *changes, more=False, source="notion"):
    return dict(source=source, cursor=cursor, more=more, changes=list(changes))


class SyncTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.feed = AsyncMock()
        self.auth = AsyncMock(return_value=SecretStr("fixture"))
        self.user = next(u for u in get_synthetic_users() if u["user_id"] == "u-new-hire")
        self.connector = SyncConnector("notion", self.feed, self.auth, POLICIES, options=SyncOptions(attempts=3))
        self.client = MCPClient({"notion": self.connector})

    async def search(self):
        rows, _ = await self.client.call("notion_mcp", "search", {"query": "atlas"})
        return rows

    def decisions(self, rows):
        return run_permission_check(UserProfile.model_validate(self.user), rows)

    async def test_all_sources_and_id_namespaces(self):
        settings = Settings(_env_file=None, notion_provider="sync", wiki_provider="sync",
                            slack_provider="sync", sharepoint_provider="sync")
        connectors = {}
        for source in SOURCE_BY_SERVER.values():
            feed = AsyncMock()
            feed.fetch.return_value = page("one", upsert(), source=source)
            connectors[source] = SyncConnector(source, feed, self.auth, POLICIES)
        client = MCPClient(build_registry(settings, synced=connectors))
        with patch("app.rag.vector_store.get_openai_provider") as embeddings:
            for server, source in SOURCE_BY_SERVER.items():
                rows, _ = await client.call(server, "search", {"query": "atlas"})
                self.assertEqual(rows[0]["chunk_id"], f"{source}:doc::0")
                self.assertEqual(rows[0]["source"], source)
            embeddings.assert_not_called()

    def test_unbound_or_mismatched_source_stops_startup(self):
        settings = Settings(_env_file=None, slack_provider="sync")
        for bindings in (None, {"slack": self.connector}):
            with self.assertRaisesRegex(ValueError, "slack"):
                build_registry(settings, synced=bindings)

    async def test_pagination_replacement_permissions_and_deletion(self):
        self.feed.fetch.side_effect = [
            page("a", upsert(), more=True), page("b", upsert("two", policy="staff")),
            page("c", upsert(content="Atlas revised.", policy="private"),
                 dict(action="delete", document_id="two")),
            page("d", dict(action="delete", document_id="doc")), page("d"),
        ]
        first = self.decisions(await self.search())
        self.assertEqual([r["allowed"] for r in first], [True, False])
        self.assertNotIn("reader_ids", first[0])
        refreshed = await self.search()
        self.assertEqual(refreshed[0]["text"], "Atlas revised.")
        updated = self.decisions(refreshed)
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["chunk_id"], first[0]["chunk_id"])
        self.assertEqual(updated[0]["text"], "")
        self.assertFalse(updated[0]["allowed"])
        self.assertEqual(await self.search(), [])
        self.assertEqual(await self.search(), [])
        self.assertEqual([c.args[0] for c in self.feed.fetch.await_args_list], [None, "a", "b", "c", "d"])

    async def test_failed_page_does_not_publish_or_advance(self):
        self.feed.fetch.side_effect = [
            page("a", upsert()), page("b", upsert("pending"), more=True),
            page("c", upsert(policy="unmapped")), page("d", upsert(policy="private")),
        ]
        await self.search()
        with self.assertRaisesRegex(ValueError, "Unmapped"):
            await self.search()
        rows = await self.search()
        self.assertEqual(self.feed.fetch.await_args.args[0], "a")
        self.assertEqual(len(rows), 1)
        self.assertFalse(self.decisions(rows)[0]["allowed"])

    async def test_reject_unknown_fields_untrusted_links_and_cross_source(self):
        for bad in (page("x", upsert(allowed=True)), page("x", upsert(url="https://example.org/?private=1")),
                    page("x", upsert(policy=None)),
                    page("x", upsert(content=" "))):
            self.feed.fetch.return_value = bad
            with self.assertRaisesRegex(MCPToolError, "Invalid search results"):
                await self.search()
            self.assertIsNone(self.feed.fetch.await_args.args[0])
        self.feed.fetch.return_value = page("x", upsert(), source="slack")
        with self.assertRaisesRegex(ValueError, "different source"):
            await self.search()
        with self.assertRaises(ValidationError):
            SourcePolicy(department="HR", sensitivity="public")

    async def test_rate_limit_and_transient_retry_use_same_cursor(self):
        self.feed.fetch.side_effect = [RateLimited(0), TimeoutError(), page("ok", upsert())]
        stats = RetrievalMetrics()
        with measure_retrieval(stats), patch("app.connectors.sync.asyncio.sleep", new_callable=AsyncMock) as sleep:
            self.assertEqual(len(await self.search()), 1)
        self.assertEqual([c.args[0] for c in sleep.await_args_list], [0, 0.5])
        self.assertEqual(self.auth.await_count, 3)
        self.assertEqual((stats.sync_pages, stats.sync_retries, stats.sync_rate_limits), (1, 2, 1))
        self.assertTrue(all(c.args[0] is None for c in self.feed.fetch.await_args_list))

    async def test_long_retry_after_persists_across_requests(self):
        self.feed.fetch.side_effect = [page("a", upsert()), RateLimited(120)]
        await self.search()
        for _ in range(2):
            with self.assertRaises(SourceUnavailable):
                await self.search()
        self.assertEqual(self.feed.fetch.await_count, 2)

    async def test_credentials_and_page_limits(self):
        self.auth.return_value = SecretStr("")
        with self.assertRaisesRegex(ValueError, "credential"):
            await self.search()
        self.feed.fetch.assert_not_awaited()
        self.auth.return_value = SecretStr("fixture")
        self.feed.fetch.return_value = page("a", upsert(), more=True)
        connector = SyncConnector("notion", self.feed, self.auth, POLICIES, options=SyncOptions(max_pages=1))
        with self.assertRaises(SourceUnavailable):
            await connector.search("atlas", 1)
        with self.assertRaisesRegex(ValueError, "cursor"):
            await self.search()

    async def test_concurrent_searches_never_publish_an_older_version(self):
        self.feed.fetch.side_effect = [page("a", upsert()), page("b", upsert(content="Atlas revised."))]
        first, second = await asyncio.gather(self.search(), self.search())
        self.assertNotEqual(first[0]["text"], second[0]["text"])
        self.assertEqual(self.feed.fetch.await_args.args[0], "a")

    async def test_graph_excludes_denied_source_content(self):
        self.feed.fetch.return_value = page(
            "a", upsert(), upsert("restricted", policy="private", content="Atlas hidden-body.",
                                 title="Atlas hidden-title", url="https://example.org/hidden-url"),
        )
        emit = AsyncMock()
        plan = {"sources_to_search": ["notion"], "search_query": "atlas"}
        with (
            patch.object(retrieval_agent, "mcp_client", self.client),
            patch.object(langsmith_metrics, "_client", return_value=None),
            patch.object(graph, "run_query_understanding", return_value=(plan, TokenUsage(), 1, "mock")),
            patch.object(graph, "run_synthesis", return_value=({}, TokenUsage(), 1, "mock")) as synth,
        ):
            await graph.run_orchestration("atlas", self.user, emit)
        self.assertEqual([r["chunk_id"] for r in synth.await_args.args[1]], ["notion:doc::0"])
        self.assertNotIn("hidden-", str(synth.await_args))
        self.assertNotIn("hidden-", str(emit.await_args_list))
        self.assertEqual(sum(c.args[0].event_type == "access_decision" for c in emit.await_args_list), 2)

    async def test_permission_only_change_revokes_access_without_replacing_content(self):
        self.feed.fetch.side_effect = [
            page("a", upsert()), page("b", upsert(policy="private")), page("b"),
        ]
        self.assertTrue(self.decisions(await self.search())[0]["allowed"])
        self.assertFalse(self.decisions(await self.search())[0]["allowed"])
        with patch("app.connectors.sync.VectorStore") as rebuild:
            self.assertFalse(self.decisions(await self.search())[0]["allowed"])
            rebuild.assert_not_called()

    async def test_exhaustion_is_bounded_and_does_not_skip_changes(self):
        self.feed.fetch.side_effect = [ConnectionError(), TimeoutError(), TimeoutError(), page("a", upsert())]
        with patch("app.connectors.sync.asyncio.sleep", new_callable=AsyncMock) as sleep:
            with self.assertRaises(SourceUnavailable):
                await self.search()
            self.assertEqual(sleep.await_count, 2)
            self.assertEqual(self.feed.fetch.await_count, 3)
            self.assertEqual(len(await self.search()), 1)
            self.assertIsNone(self.feed.fetch.await_args.args[0])

    async def test_auth_rejection_is_not_retried(self):
        self.auth.side_effect = PermissionError("Credential rejected")
        with self.assertRaises(PermissionError):
            await self.search()
        self.auth.assert_awaited_once()
        self.feed.fetch.assert_not_awaited()
