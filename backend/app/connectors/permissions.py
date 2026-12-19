"""Translate provider identities into explicit grants before deterministic RBAC."""
from collections.abc import Mapping, Sequence
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.models.knowledge import NonEmpty
from app.models.schemas import Sensitivity

# Reject whitespace rather than accidentally merging two distinct provider IDs.
Identifier = Annotated[str, Field(strict=True, pattern=r"^\S+$")]


class SourcePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True,
                              revalidate_instances="always")

    department: NonEmpty
    sensitivity: Sensitivity
    reader_ids: tuple[Identifier, ...] = Field(repr=False)

    @classmethod
    def from_principals(
        cls, department: str, sensitivity: Sensitivity,
        principals: Sequence[str], identities: Mapping[str, str],
    ) -> "SourcePolicy":
        """Use a trusted, workspace-specific map after expanding group membership."""
        if isinstance(principals, (str, bytes)):
            raise ValueError("Expected a collection of principals")
        try:
            readers = tuple(dict.fromkeys(identities[key] for key in principals))
        except KeyError:
            raise ValueError("Unmapped source principal") from None
        return cls(department=department, sensitivity=sensitivity, reader_ids=readers)
