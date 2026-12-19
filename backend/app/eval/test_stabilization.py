from unittest import TestCase

from app.models.schemas import EventType, TraceEvent
from app.observability.metrics import RunRegistry
from app.security.evidence import EvidenceConflict, check_claims


class StabilizationTests(TestCase):
    def test_quantities_dates_and_negation(self):
        for claim, quote in (
            ("Leave lasts ninety days", "Leave lasts 20 days"),
            ("Leave lasts 20 weeks", "Leave lasts 20 days"),
            ("The fee is 25%", "The fee is 2.5%"),
            ("The limit is $30,000", "The limit is $3,000"),
            ("Due January 12, 2027", "Due February 12, 2027"),
            ("Remote access is allowed", "Remote access is not allowed"),
        ):
            with self.subTest(claim=claim), self.assertRaises(EvidenceConflict):
                check_claims(claim + " [1].", {1: quote})
        check_claims("Leave lasts twenty days [1].", {1: "Leave lasts 20 days."})
        check_claims("The limit is $30000 [1].", {1: "The limit is $30,000."})

    def test_values_must_match_their_own_citation_group(self):
        quotes = {1: "Leave lasts 20 days", 2: "Notice requires 30 days"}
        with self.assertRaises(EvidenceConflict):
            check_claims("Leave lasts 30 days [1]. Notice requires 20 days [2].", quotes)
        with self.assertRaises(EvidenceConflict):
            check_claims("Leave lasts 20 days [1]. Extra leave is guaranteed.", quotes)
        check_claims("Leave lasts 20 days [1]. Notice requires 30 days [2].", quotes)

    def test_retention_evicts_by_completion_and_protects_active_runs(self):
        registry = RunRegistry(limit=2)
        registry.start("active")
        for run in ("one", "two", "three"):
            registry.start(run)
            registry.finish(run)
        self.assertEqual(registry.all_run_ids(), ["active", "two", "three"])
        registry.add("active", TraceEvent(event_type=EventType.RUN_STARTED, run_id="active"))
        registry.finish("active")
        self.assertEqual(len(registry.get("active")), 1)
        self.assertEqual(registry.all_run_ids(), ["active", "three"])
