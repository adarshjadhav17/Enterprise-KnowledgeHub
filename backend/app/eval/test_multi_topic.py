"""Policy regression cases use the application's synthetic documents."""
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from app.agents.synthesis_agent import SynthesisError, run_synthesis, validate_answer
from app.data.synthetic_data import DOCUMENTS
from app.eval.eval_dataset import EVAL_CASES
from app.models.schemas import TokenUsage
from app.observability import langsmith_metrics
from app.orchestrator.graph import synthesis_node
from app.observability.metrics import run_registry
from app.security.evidence import EvidenceConflict, check_claims


class MultiTopicTests(IsolatedAsyncioTestCase):
    def setUp(self):
        docs = {d["id"]: d for d in DOCUMENTS}
        self.context = [
            dict(**docs[key], chunk_id=key + "::0", text=docs[key]["content"], allowed=True)
            for key in ("pdf-001", "notion-005")
        ]
        self.expenses, self.remote = [c["text"] for c in self.context]
        self.query = next(c.query for c in EVAL_CASES if c.id == "remote-expenses")
        self.policy = "Employees on hybrid teams are expected in the office Tuesday-Thursday [2]."
        self.deadline = "Submit reimbursement requests within 90 days of the expense date [1]."

    def answer(self, expense):
        return dict(answer=self.policy + "\n\n" + expense, confidence=0.95,
                    citation_chunk_ids=["notion-005::0", "pdf-001::0"],
                    evidence_quotes=[self.remote, self.expenses])

    def test_individual_and_combined_answers(self):
        split = self.expenses.replace("does.", "does [1].").replace("possible.", "possible [1].")
        for expense in (self.expenses + " [1].", split + " [1].", self.deadline):
            with self.subTest(expense=expense):
                check_claims(expense, {1: self.expenses})
                check_claims(self.policy, {2: self.remote})
                raw = self.answer(expense)
                self.assertEqual(validate_answer(raw, self.context)["answer"], raw["answer"])

    def test_reversals_and_bad_numbers_are_still_rejected(self):
        for claim in (
            self.deadline.replace("90", "91"),
            self.deadline.replace("within", "more than"),
            self.deadline.replace("expense date", "approval date"),
            "Reimbursement requests submitted within 90 days of the expense date will not be honored [1].",
            "Reimbursement requests submitted within 90 days of the expense date will be honored [1].",
            "Business expenses under $75 require a receipt [1].",
            "Business expenses under $85 do not require a receipt [1].",
            "Meals while traveling are capped at $90/day [1].",
        ):
            with self.subTest(claim=claim), self.assertRaises(EvidenceConflict) as caught:
                validate_answer(self.answer(claim), self.context)
            self.assertEqual(caught.exception.claim, 2)
            self.assertEqual(caught.exception.positions, (1,))

    async def test_second_failure_returns_only_verified_source(self):
        raw = self.answer(self.deadline.replace("90", "999"))
        emit = AsyncMock()
        run_id = "multi-topic-test"
        run_registry.start(run_id)
        self.addCleanup(run_registry.finish, run_id)
        with patch.object(langsmith_metrics, "_client", return_value=None), patch(
            "app.agents.synthesis_agent.call_llm_json", return_value=(raw, TokenUsage(), 2, "mock")
        ) as llm:
            result = await synthesis_node(dict(query=self.query, context_chunks=self.context,
                                               run_id=run_id, emit=emit))
        self.assertEqual(llm.await_count, 2)
        correction = llm.await_args.kwargs["correction"]
        self.assertIn("Unsupported quantity or date at claim 2 (citations [1])", correction)
        self.assertNotIn("999", correction)
        answer = result["final_answer"]
        self.assertIn("Partial answer", answer["answer"])
        self.assertIn(self.policy, answer["answer"])
        self.assertEqual(answer["citation_chunk_ids"], ["notion-005::0"])
        self.assertNotIn("999", str(emit.await_args_list))
        self.assertFalse(emit.await_args.args[0].guardrails[-1].passed)

    async def test_partial_recovery_rejects_paraphrases_and_bad_citation_metadata(self):
        raw = self.answer(self.deadline.replace("90", "999"))
        for change in (
            dict(answer=raw["answer"].replace("Employees", "Staff")),
            dict(citation_chunk_ids=["notion-005::0", "unknown::0"]),
            dict(evidence_quotes=[self.remote, "Invented evidence text."]),
        ):
            with self.subTest(change=change), patch(
                "app.agents.synthesis_agent.call_llm_json",
                return_value=({**raw, **change}, TokenUsage(), 2, "mock"),
            ), self.assertRaises(SynthesisError) as caught:
                await run_synthesis(self.query, self.context)
            self.assertIsNone(caught.exception.partial)
