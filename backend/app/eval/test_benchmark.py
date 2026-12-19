"""Regression tests for the benchmark itself. No live providers required."""
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app.observability.metrics import compute_cost
from app.connectors.registry import offline_registry
from app.eval import eval_runner as runner
from app.eval.eval_dataset import EVAL_CASES
from app.mcp.servers import MCPClient
from app.models.schemas import TokenUsage


class BenchmarkTests(IsolatedAsyncioTestCase):
    async def test_offline_report(self):
        with patch.object(runner, "run_faithfulness_eval") as live:
            report = await runner.benchmark(False)
        live.assert_not_called()
        self.assertTrue(report["passed"])
        summary = report["summary"]
        self.assertEqual(summary["rbac_passed"], 130)
        self.assertEqual(summary["concurrent_passed"], 15)
        self.assertAlmostEqual(summary["precision_at_3"], 36 / 99)
        self.assertEqual(summary["no_hit_accuracy"], 1)
        serialized = json.dumps(report)
        for case in EVAL_CASES:
            self.assertNotIn(case.query, serialized)

    async def test_false_positive_and_access_leak_fail(self):
        row = dict(document_id="notion-004", chunk_id="notion-004::0",
                   text="sample", allowed=True, score=1.0)
        self.assertFalse(runner.score_case(EVAL_CASES[1], [row])["passed"])
        self.assertFalse(runner.score_case(EVAL_CASES[-1], [row])["retrieval_ok"])

    async def test_failed_matrix_stops_paid_checks(self):
        with patch.object(runner, "permission_matrix", return_value={"bad": False}), \
             patch.object(runner, "run_faithfulness_eval") as live:
            report = await runner.benchmark(True)
        self.assertFalse(report["passed"])
        live.assert_not_called()

    async def test_live_grade_and_cost(self):
        client = MCPClient(offline_registry())
        usage = TokenUsage(total_tokens=10, cost_usd=0.01)
        answer = dict(answer="Sample [1]", citation_chunk_ids=["notion-001::0"])
        grade = dict(faithfulness_score=0.5, verdict="partially_faithful",
                     unsupported_claims=["private response"])
        with patch.object(runner, "run_synthesis", return_value=(answer, usage, 2, "mock")), \
             patch.object(runner, "call_llm_json", return_value=(grade, usage, 3, "mock")):
            result = await runner.live_case(client, EVAL_CASES[0])
        self.assertFalse(result["passed"])
        self.assertEqual(result["tokens"], 20)
        self.assertEqual(result["cost_usd"], 0.02)
        self.assertEqual(result["model_ms"], 5)
        self.assertEqual(result["faithfulness"], 0.5)
        self.assertNotIn("private response", json.dumps(result))

    async def test_mismatched_and_unknown_ids_fail_before_synthesis(self):
        case = EVAL_CASES[1]
        for doc in ("notion-001", "unknown"):
            row = dict(document_id=doc, chunk_id="notion-004::0",
                       text="sample", allowed=True, score=1.0)
            score = runner.score_case(case, [row])
            self.assertFalse(score["identity_ok"])
            self.assertFalse(score["passed"])
            self.assertEqual(score["recall_at_k"], 0)
            with patch.object(runner, "_retrieve_for_user", return_value=[row]), \
                 patch.object(runner, "run_synthesis") as synthesis:
                result = await runner.live_case(MCPClient(offline_registry()), case)
            synthesis.assert_not_called()
            self.assertFalse(result["passed"])

    async def test_provider_failures_preserve_usage_and_continue(self):
        usage = TokenUsage(total_tokens=10, cost_usd=0.01)
        answer = dict(answer="Sample [1]", citation_chunk_ids=["notion-001::0"])
        responses = [(answer, usage, 2, "mock"), runner.OpenAIError("private error"),
                     (runner.abstention(), TokenUsage(), 0, "none")]
        with patch.object(runner, "EVAL_CASES", EVAL_CASES[:3]), \
             patch.object(runner, "run_synthesis", side_effect=responses), \
             patch.object(runner, "call_llm_json", side_effect=TimeoutError("private timeout")):
            grades = await runner.run_faithfulness_eval()
        self.assertEqual(len(grades), 3)
        self.assertEqual([r["stage"] for r in grades[:2]], ["judge", "synthesis"])
        self.assertTrue(all(r["error"] == "provider_error" for r in grades[:2]))
        self.assertEqual(grades[0]["tokens"], 10)
        self.assertEqual(grades[0]["cost_usd"], 0.01)
        self.assertNotIn("private", json.dumps(grades))

    async def test_synthesis_citation_and_judge_with_simulated_provider(self):
        quote = "Full-time employees accrue 20 days of PTO per year"
        answer = dict(answer=f"{quote} [1].", citation_chunk_ids=["notion-001::0"],
                      evidence_quotes=[quote], confidence=0.9)
        grade = dict(faithfulness_score=1.0, verdict="faithful", unsupported_claims=[])
        model = AsyncMock()
        model.ainvoke.side_effect = [
            SimpleNamespace(content=json.dumps(payload),
                            usage_metadata={"input_tokens": 100, "output_tokens": 20})
            for payload in (answer, grade)
        ]
        with patch("app.agents.llm._get_llm", return_value=model):
            result = await runner.live_case(MCPClient(offline_registry()), EVAL_CASES[0])
        self.assertTrue(result["passed"])
        self.assertEqual(result["tokens"], 240)
        self.assertEqual(result["cost_usd"], 2 * compute_cost(100, 20))
        self.assertNotIn(quote, json.dumps(result))
