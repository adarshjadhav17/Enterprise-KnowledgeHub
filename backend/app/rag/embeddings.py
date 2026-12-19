"""
Embedding provider abstraction.

TF-IDF is used for the first local search. OpenAI embeddings are available
as a semantic fallback when the local search has no qualifying match.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol, cast

import numpy as np

from app.config import get_settings
from app.observability.retrieval import record_embedding

settings = get_settings()


class _DenseConvertible(Protocol):
    def toarray(self) -> np.ndarray: ...


class EmbeddingProvider(ABC):
    @abstractmethod
    def fit(self, corpus: list[str]) -> None:
        """Called once at startup with every chunk's text (no-op for API-based providers)."""

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """Returns an (n, d) matrix of embeddings."""


class TfidfEmbeddings(EmbeddingProvider):
    def __init__(self) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer

        # Keep compounds such as "bake-off" distinct from standalone words.
        self._vectorizer = TfidfVectorizer(
            stop_words="english", max_features=4096, token_pattern=r"(?u)\b\w\w+(?:-\w+)*\b"
        )
        self._fitted = False

    def fit(self, corpus: list[str]) -> None:
        self._vectorizer.fit(corpus)
        self._fitted = True

    def embed(self, texts: list[str]) -> np.ndarray:
        if not self._fitted:
            raise RuntimeError("TfidfEmbeddings.fit() must be called before embed()")
        matrix = cast(_DenseConvertible, self._vectorizer.transform(texts))
        return matrix.toarray()


class OpenAIEmbeddings(EmbeddingProvider):
    def __init__(self) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_embedding_model

    def fit(self, corpus: list[str]) -> None:
        pass

    def embed(self, texts: list[str]) -> np.ndarray:
        try:
            response = self._client.embeddings.create(model=self._model, input=texts)
        except Exception:
            record_embedding(None, failed=True)
            raise
        record_embedding(getattr(getattr(response, "usage", None), "total_tokens", None))
        vectors = [item.embedding for item in response.data]
        return np.array(vectors)


def get_openai_provider() -> OpenAIEmbeddings | None:
    return OpenAIEmbeddings() if settings.openai_api_key else None
