"""Exercise untrusted responses through the real parsing and agent boundaries."""
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

from app.agents.llm import ModelOutputError, extract_json
from app.agents.synthesis_agent import abstention, run_synthesis, validate_answer
from app.data.synthetic_data import get_synthetic_users
from app.models.model_outputs import JudgeOutput, QueryPlan
from app.observability import langsmith_metrics
from app.orchestrator import graph


def response(content):
    return SimpleNamespace(content=content, usage_metadata={"input_tokens": 10, "output_tokens": 2})


class ModelOutputTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.chunks = [
            dict(chunk_id="wiki::0", text="Leave lasts twenty days.", title="Leave", source="wiki",
                 allowed=True, department="HR", sensitivity="public", url="demo", score=0.5),
            dict(chunk_id="wiki::1", text="Contact HR for help.", title="Help", source="wiki",
                 allowed=True, department="HR", sensitivity="public", url="demo", score=0.4),
        ]
        self.plan = dict(search_query="leave", sources_to_search=["wiki"], reasoning="Search wiki.")
        self.answer = dict(answer="Twenty days [1].", citation_chunk_ids=["wiki::0"],
                           evidence_quotes=["lasts twenty days"], confidence=0.9)
        self.client = self.enterContext(patch.object(langsmith_metrics, "_client"))
        self.llm = self.enterContext(patch("app.agents.llm._get_llm")).return_value
        self.llm.ainvoke = AsyncMock()

    def test_strict_json_and_schema(self):
        for text in ('{"a":1,"a":2}', '[]', 'extra {}', '{} {}', 'private-response'):
            with self.assertRaises(ValueError) as failure:
                extract_json(text)
            self.assertNotIn("private-response", str(failure.exception))
        for change in (dict(search_query=" "), dict(sources_to_search=[]),
                       dict(sources_to_search=["unknown"]), dict(sources_to_search=["wiki", "wiki"]),
                       dict(extra=True), dict(reasoning=3)):
            with self.assertRaises(ValidationError):
                QueryPlan.model_validate({**self.plan, **change})
        with self.assertRaises(ValidationError):
            JudgeOutput.model_validate(dict(verdict="maybe", faithfulness_score=2, unsupported_claims=[]))

    def test_malformed_citations_and_evidence(self):
        for change in (
            dict(answer="No citation"), dict(answer="Answer [0]"), dict(answer="Answer [1] [3]"),
            dict(answer="Answer [1][bad]"), dict(answer="[1]"), dict(answer="Answer [2]"),
            dict(citation_chunk_ids=["wiki"]), dict(citation_chunk_ids=["denied::0"]),
            dict(citation_chunk_ids=["wiki::0", "wiki::0"]), dict(evidence_quotes=[]),
            dict(evidence_quotes=["Contact HR for help."]), dict(evidence_quotes=["days"]),
            dict(confidence=1.1), dict(confidence="0.8"), dict(confidence=float("nan")),
            dict(answer="Invented", citation_chunk_ids=[], evidence_quotes=[], confidence=0),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_answer({**self.answer, **change}, self.chunks)

    def test_repeated_citations_and_out_of_order_positions(self):
        raw = dict(answer="Ask HR [2]. Twenty days [1]. HR can help [2].",
                   citation_chunk_ids=["wiki::1", "wiki::0"], confidence=1,
                   evidence_quotes=["Contact HR for help.", "lasts twenty days"])
        result = validate_answer(raw, self.chunks)
        self.assertNotIn("evidence_quotes", result)
        self.assertEqual(result["citation_chunk_ids"], raw["citation_chunk_ids"])

    async def test_context_must_be_explicitly_allowed(self):
        for allowed in (None, False, "true"):
            with self.assertRaises(ValueError):
                await run_synthesis("leave", [{**self.chunks[0], "allowed": allowed}])
        self.llm.ainvoke.assert_not_awaited()

    async def test_insufficient_context_discards_model_prose(self):
        self.llm.ainvoke.return_value = response(json.dumps(dict(
            answer="", confidence=0, citation_chunk_ids=[], evidence_quotes=[])))
        result, usage, _, _ = await run_synthesis("question", self.chunks)
        self.assertEqual(result, abstention())
        self.assertEqual(usage.total_tokens, 12)

    async def test_bad_plan_stops_retrieval(self):
        self.llm.ainvoke.return_value = response('{"search_query":"private-response"}')
        emit = AsyncMock()
        with patch.object(graph, "run_retrieval") as search, self.assertRaises(ModelOutputError):
            await graph.run_orchestration("question", {}, emit)
        search.assert_not_called()
        self.assertFalse(emit.await_args.args[0].guardrails[0].passed)
        self.assertNotIn("private-response", str(emit.await_args_list))

    async def test_graph_validates_before_streaming_and_keeps_usage(self):
        for content, valid in ((json.dumps(self.answer), True), ("private-response", False),
                               (json.dumps({**self.answer, "citation_chunk_ids": ["private-response"]}), False)):
            self.llm.ainvoke.side_effect = [response(json.dumps(self.plan)), response(content)] + ([] if valid else [response(content)])
            emit = AsyncMock()
            with patch.object(graph, "run_retrieval", return_value=(self.chunks, [])):
                _, state = await graph.run_orchestration("leave", get_synthetic_users()[0], emit)
            event = emit.await_args.args[0]
            self.assertEqual(event.guardrails[0].passed, valid)
            self.assertEqual(state["total_tokens"], 24 if valid else 36)
            self.assertEqual(event.payload["citation_chunk_ids"], ["wiki::0"] if valid else [])
            self.assertNotIn("evidence_quotes", event.payload)
            self.assertNotIn("private-response", str(emit.await_args_list))
            self.assertNotIn("private-response", str(self.client.mock_calls))

    async def test_real_quote_cannot_support_wrong_number(self):
        answer = {**self.answer, "answer": "Leave lasts 90 days [1].",
                  "evidence_quotes": ["Leave lasts 20 days."]}
        chunks = [{**self.chunks[0], "text": "Leave lasts 20 days."}]
        self.llm.ainvoke.side_effect = [response(json.dumps(self.plan))] + [response(json.dumps(answer))] * 2
        emit = AsyncMock()
        with patch.object(graph, "run_retrieval", return_value=(chunks, [])):
            await graph.run_orchestration("leave", get_synthetic_users()[0], emit)
        event = emit.await_args.args[0]
        checks = {g.check_name: g.passed for g in event.guardrails}
        self.assertTrue(checks["citation_grounding_check"])
        self.assertFalse(checks["claim_consistency"])
        self.assertEqual(event.payload["citation_chunk_ids"], [])
        self.assertNotIn("90 days", str(emit.await_args_list))

    async def test_retry_is_private_and_only_cited_answers_count_as_recovered(self):
        invalid = {**self.answer, "citation_chunk_ids": ["private-response"]}
        empty = dict(answer="", citation_chunk_ids=[], evidence_quotes=[], confidence=0)
        denied = {**self.chunks[0], "chunk_id": "restricted::0", "text": "private-source",
                  "sensitivity": "confidential", "department": "Finance"}
        user = next(u for u in get_synthetic_users() if u["user_id"] == "u-new-hire")
        for final, recovered in ((self.answer, True), (empty, False), (invalid, False)):
            self.client.reset_mock()
            self.llm.ainvoke.reset_mock()
            self.llm.ainvoke.side_effect = [
                response(json.dumps(value)) for value in (self.plan, invalid, final)
            ]
            emit = AsyncMock()
            with patch.object(graph, "run_retrieval", return_value=([*self.chunks, denied], [])) as search:
                _, state = await graph.run_orchestration("leave", user, emit)
            search.assert_awaited_once()
            self.assertEqual(self.llm.ainvoke.await_count, 3)
            first, second = [call.args[0] for call in self.llm.ainvoke.await_args_list[1:]]
            self.assertTrue(second.startswith(first.rstrip()))
            self.assertIn("Citation IDs", second)
            self.assertNotIn("private-source", second)
            self.assertNotIn("private-response", second)
            self.assertNotIn("private-response", str(emit.await_args_list))
            events = [call.args[0] for call in emit.await_args_list]
            self.assertEqual(events[-2].guardrails[0].check_name, "synthesis_first_attempt")
            self.assertEqual(state["total_tokens"], 36)
            self.assertEqual(events[-1].token_usage.total_tokens, 24)
            self.assertEqual(bool(events[-1].payload["citation_chunk_ids"]), recovered)
            spans = self.client.return_value.create_run.call_args_list
            metrics = next(c.kwargs["outputs"] for c in spans if c.kwargs["name"] == "Synthesis")
            self.assertEqual(metrics["retry_count"], 1)
            self.assertTrue(metrics["retry_due_to_ids"])
            self.assertEqual(metrics["retry_recovered"], recovered)
            self.assertEqual(metrics["withheld"], final == invalid)
            self.assertNotIn("private-", str(spans))
