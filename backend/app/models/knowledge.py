"""Normalized search results at the connector boundary."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.schemas import Sensitivity

Source = Literal["wiki", "notion", "slack", "sharepoint_pdf"]
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class KnowledgeChunk(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always",
                              hide_input_in_errors=True)

    chunk_id: NonEmpty
    document_id: NonEmpty
    source: Source
    title: NonEmpty
    text: NonEmpty
    url: NonEmpty
    department: NonEmpty
    sensitivity: Sensitivity
    # Absent on legacy mock rows. An explicit empty grant denies everyone.
    reader_ids: tuple[NonEmpty, ...] | None = None
    retrieval_method: Literal["tfidf", "semantic", "connector"] = "connector"
    score: float = Field(strict=True, allow_inf_nan=False, ge=0, le=1)


def require_unique_chunks(chunks: list[dict]) -> None:
    """Citation lookups are keyed by chunk ID across all sources."""
    if len({chunk["chunk_id"] for chunk in chunks}) != len(chunks):
        raise ValueError("Duplicate chunk IDs in retrieval results")
