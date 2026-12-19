"""Exercise the graph without sending queries to external services."""
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app.models.schemas import TokenUsage
from app.observability import langsmith_metrics
from app.orchestrator import graph


class TraceTests(IsolatedAsyncioTestCase):
    async def test_agent_tree_and_privacy(self):
        user = dict(user_id="private-id", display_name="private-name", role="staff",
                    department="Sales", clearance="public")
        chunks = [
            dict(chunk_id=level, text="private-text", title="private-title",
                 url="private-url", department="Finance", sensitivity=level, source="wiki")
            for level in ("public", "confidential")
        ]
        usage = TokenUsage(total_tokens=5, cost_usd=0.001)
        plan = {"sources_to_search": ["wiki"], "search_query": "private-search"}
        answer = {"answer": "private-answer"}
        with (
            patch.object(langsmith_metrics, "_client") as client,
            patch.object(graph, "run_query_understanding", return_value=(plan, usage, 1, "test")),
            patch.object(graph, "run_retrieval", return_value=(chunks, [])),
            patch.object(graph, "run_synthesis", return_value=(answer, usage, 2, "test")) as synth,
        ):
            await graph.run_orchestration("private-query", user, AsyncMock())

        self.assertEqual([c["chunk_id"] for c in synth.await_args.args[1]], ["public"])
        calls = client.return_value.create_run.call_args_list
        self.assertNotIn("private-", str(calls))
        self.assertEqual(len(calls), 8)
        spans = {call.kwargs["name"]: call.kwargs for call in calls}
        root = spans.pop("Knowledge search")
        self.assertEqual(root["outputs"]["tokens"], 10)
        self.assertEqual(spans["Permission"]["outputs"]["allowed"], 1)
        self.assertEqual(spans["Permission"]["outputs"]["denied"], 1)
        self.assertEqual(spans["wiki_agent"]["outputs"]["chunks"], 2)
        self.assertTrue(spans["pdf_agent"]["outputs"]["skipped"])
        for span in spans.values():
            self.assertEqual(span["parent_run_id"], root["id"])
            self.assertEqual(span["trace_id"], root["id"])
            self.assertTrue(span["dotted_order"].startswith(root["dotted_order"] + "."))

    async def test_failure_is_redacted_and_propagates(self):
        with (
            patch.object(langsmith_metrics, "_client") as client,
            patch.object(graph, "run_query_understanding", side_effect=ValueError("private-error")),
            self.assertRaises(ValueError),
        ):
            await graph.run_orchestration("private-query", {}, AsyncMock())
        calls = client.return_value.create_run.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call.kwargs["error"] for call in calls))
        self.assertNotIn("private-", str(calls))

    def test_export_failure_does_not_interrupt_search(self):
        with patch.object(langsmith_metrics, "_client", side_effect=RuntimeError("private-error")):
            with self.assertLogs(langsmith_metrics.logger, "WARNING") as logs:
                with langsmith_metrics.trace_metrics("Knowledge search", root=True):
                    pass
            self.assertNotIn("private-error", str(logs.output))

    async def test_access_events_match_synthesis_citation_positions(self):
        user = dict(user_id="demo", display_name="Demo", role="staff",
                    department="Sales", clearance="public")
        rows = [
            dict(chunk_id=str(i), text=text, source="wiki", title="Title", url="demo",
                 department="Finance", score=score, retrieval_method="tfidf", sensitivity=level)
            for i, (text, score, level) in enumerate([
                ("first", 0.6, "public"), ("restricted", 0.9, "confidential"),
                ("second", 0.8, "public"), ("second", 0.7, "public"),
            ])
        ]
        emit = AsyncMock()
        plan = {"sources_to_search": ["wiki"]}
        with (
            patch.object(langsmith_metrics, "_client", return_value=None),
            patch.object(graph, "run_query_understanding", return_value=(plan, TokenUsage(), 1, "test")),
            patch.object(graph, "run_retrieval", return_value=(rows, [])),
            patch.object(graph, "run_synthesis", return_value=({}, TokenUsage(), 1, "test")) as synth,
        ):
            await graph.run_orchestration("question", user, emit)
        events = [c.args[0].payload for c in emit.await_args_list if c.args[0].event_type == "access_decision"]
        self.assertEqual([e["context_position"] for e in events], [None, 1, None, 2])
        self.assertEqual([e["rank"] for e in events], [1, 2, 3, 4])
        self.assertEqual([c["chunk_id"] for c in synth.await_args.args[1]], ["2", "0"])
