"""Offline relevance and fallback checks for the mock index."""
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from app.config import get_settings
from app.eval.eval_runner import ranking_metrics
from app.rag.ranking import rank_candidates, select_context
from app.rag.vector_store import VectorStore


class RankingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = VectorStore(semantic_fallback=False)

    def test_keyword_matches_are_not_padded(self):
        with patch.object(self.store, "_semantic_scores") as fallback:
            rows = self.store.search("PTO", source="notion", top_k=3)
        fallback.assert_not_called()
        self.assertEqual([r["chunk_id"] for r in rows], ["notion-001::0"])
        self.assertGreater(rows[0]["score"], 0)

    def test_no_keyword_match_offline_returns_nothing(self):
        self.assertEqual(self.store.search("zzznomatchxyz", source="wiki"), [])

    def test_semantic_ranking_filters_nonpositive_and_respects_limit(self):
        def scores(query, candidates):
            values = np.zeros(len(candidates))
            values[:3] = [0.2, -0.1, 0.8]
            return values

        with patch.object(self.store, "_semantic_scores", side_effect=scores):
            for limit, expected in [(1, [0.8]), (3, [0.8])]:
                rows = self.store.search("zzznomatchxyz", source="wiki", top_k=limit)
                self.assertEqual([r["score"] for r in rows], expected)

    def test_weak_keyword_overlap_uses_semantic_fallback(self):
        with (
            patch.object(get_settings(), "tfidf_min_score", 0.99),
            patch.object(self.store, "_semantic_scores", return_value=np.array([0.85])) as fallback,
        ):
            rows = self.store.search("PTO", source="notion")
            fallback.assert_called_once()
            self.assertEqual(rows[0]["retrieval_method"], "semantic")

    def test_semantic_background_matches_are_removed(self):
        def scores(query, candidates):
            values = np.full(len(candidates), 0.4)
            values[:3] = [0.35, 0.39, 0.81]
            return values

        with patch.object(self.store, "_semantic_scores", side_effect=scores):
            rows = self.store.search("zzznomatchxyz", source="wiki")
        self.assertEqual(rows[0]["score"], 0.81)
        self.assertTrue(all(r["score"] >= 0.4 and r["retrieval_method"] == "semantic" for r in rows))

    def test_context_budget_ignores_denied_and_duplicate_text(self):
        def candidate(cid, text, score, method="tfidf", allowed=True):
            return dict(chunk_id=cid, text=text, score=score, retrieval_method=method, allowed=allowed)

        rows = [
            candidate("restricted", "secret", 0.99, allowed=False),
            candidate("notion", "same text", 0.65, "semantic"),
            candidate("wiki", "same  text", 0.62),
            candidate("pdf", "different", 0.35),
            candidate("slack", "last", 0.20),
        ]
        with patch.object(get_settings(), "max_context_chunks", 2):
            selected = select_context(rank_candidates(rows))
        self.assertEqual([c["chunk_id"] for c in selected], ["wiki", "pdf"])

    def test_metrics_include_missed_results(self):
        scores = ranking_metrics(["x", "y", "z"], {"y", "absent"}, k=2)
        self.assertEqual(scores, dict(precision_at_k=0.5, recall_at_k=0.5, reciprocal_rank=0.5))
        self.assertEqual(ranking_metrics([], {"missing"})["reciprocal_rank"], 0.0)
