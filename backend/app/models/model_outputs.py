"""Strict contracts for untrusted model responses. Never include raw values in errors."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models.knowledge import Source

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class ModelOutput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class QueryPlan(ModelOutput):
    search_query: Text
    sources_to_search: list[Source] = Field(min_length=1, max_length=4)
    reasoning: Text

    @field_validator("sources_to_search")
    @classmethod
    def unique_sources(cls, sources: list[Source]) -> list[Source]:
        if len(set(sources)) != len(sources):
            raise ValueError("Duplicate sources")
        return sources


class SynthesisOutput(ModelOutput):
    answer: str
    citation_chunk_ids: list[Text]
    evidence_quotes: list[Text]
    confidence: Probability


class JudgeOutput(ModelOutput):
    faithfulness_score: Probability
    unsupported_claims: list[Text]
    verdict: Literal["faithful", "partially_faithful", "unfaithful"]
