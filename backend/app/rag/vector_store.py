from __future__ import annotations

from collections.abc import Iterable
from threading import Lock

import numpy as np

from app.config import get_settings
from app.data.synthetic_data import DOCUMENTS
from app.observability.retrieval import record_fallback, record_index_build
from app.rag.chunker import chunk_document
from app.rag.embeddings import EmbeddingProvider, TfidfEmbeddings, get_openai_provider
from app.rag.query_cache import embed_query, shared_embedding


class VectorStore:
    def __init__(self, *, semantic_fallback: bool = True, documents: Iterable[dict] | None = None) -> None:
        self._semantic_fallback = semantic_fallback
        self._index_lock = Lock()
        self._tfidf_provider = TfidfEmbeddings()
        self._openai_provider: EmbeddingProvider | None = None
        self._chunks: list[dict] = []
        self._texts: list[str] = []
        self._tfidf_matrix: np.ndarray | None = None
        self._openai_matrix: np.ndarray | None = None
        self._build(DOCUMENTS if documents is None else documents)

    def _build(self, documents: Iterable[dict]) -> None:
        for doc in documents:
            for chunk in chunk_document(doc["id"], doc["content"]):
                self._chunks.append({**chunk, "doc": doc})

        if not self._chunks:
            return
        self._texts = [c["text"] for c in self._chunks]
        # Give title terms twice the frequency of body terms in lexical search.
        lexical = [f"{c['doc']['title']} {c['doc']['title']} {c['text']}" for c in self._chunks]
        self._tfidf_provider.fit(lexical)
        self._tfidf_matrix = self._tfidf_provider.embed(lexical)

    def search(self, query: str, source: str | None = None, top_k: int = 3) -> list[dict]:
        if self._tfidf_matrix is None:
            return []

        candidates = list(range(len(self._chunks)))
        if source:
            candidates = [i for i in candidates if self._chunks[i]["doc"]["source"] == source]
        if not candidates:
            return []

        query_vec = embed_query(self._tfidf_provider, query)
        scores = _cosine_similarity(query_vec, self._tfidf_matrix[candidates])

        settings = get_settings()
        method = "tfidf"
        threshold = settings.tfidf_min_score
        if not np.any((scores > 0) & (scores >= threshold)):
            semantic = self._semantic_scores(query, candidates)
            if semantic is None:
                return []
            scores = semantic
            method = "semantic"
            threshold = settings.semantic_min_score
            # Suppress generic matches in larger pools using the source's
            # median similarity plus one median absolute deviation.
            if len(scores) >= 4:
                median = float(np.median(scores))
                threshold = max(threshold, median + float(np.median(np.abs(scores - median))))

        # A source can return fewer than top_k. Keep the original document order
        # for ties and never fill the remaining slots with nonpositive matches.
        matches = ((idx, score) for idx, score in zip(candidates, scores) if score > 0 and score >= threshold)
        ranked = sorted(matches, key=lambda item: item[1], reverse=True)[:top_k]

        results = []
        for idx, score in ranked:
            chunk = self._chunks[idx]
            doc = chunk["doc"]
            results.append({
                "document_id": doc["id"],
                "chunk_id": chunk["chunk_id"],
                "text": chunk["text"],
                "score": float(score),
                "retrieval_method": method,
                "source": doc["source"],
                "title": doc["title"],
                "department": doc["department"],
                "sensitivity": doc["sensitivity"],
                "url": doc["url"],
                **({"reader_ids": doc["reader_ids"]} if "reader_ids" in doc else {}),
            })
        return results

    def _semantic_scores(self, query: str, candidates: list[int]) -> np.ndarray | None:
        if not self._semantic_fallback:
            return None
        with self._index_lock:
            if self._openai_provider is None:
                self._openai_provider = get_openai_provider()
            provider = self._openai_provider
            if provider is None:
                return None

        record_fallback()

        def build_index() -> np.ndarray:
            with self._index_lock:
                if self._openai_matrix is None:
                    provider.fit(self._texts)
                    self._openai_matrix = provider.embed(self._texts)
                    record_index_build()
                return self._openai_matrix

        matrix = shared_embedding(provider, None, build_index)
        query_vec = embed_query(provider, query)
        return _cosine_similarity(query_vec, matrix[candidates])


def _cosine_similarity(vec: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    vec_norm = np.linalg.norm(vec) + 1e-9
    matrix_norms = np.linalg.norm(matrix, axis=1) + 1e-9
    return np.clip((matrix @ vec) / (matrix_norms * vec_norm), -1.0, 1.0)
