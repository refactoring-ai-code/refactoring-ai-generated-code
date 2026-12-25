"""Negotiated patch proposals. Never coerce a v2 proposal into a CIR 1.0 candidate."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import (
    ContractModel,
    Identifier,
    ModelProvenance,
    PatchCandidate,
    PathValue,
    Scope,
    Sha256,
    Text,
    ToolProvenance,
)

VERSION = "2.0.0"


class Target(ContractModel):
    path: PathValue
    file_sha256: Sha256
    location_id: Identifier
    symbol_id: Identifier | None
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]


class Deterministic(ContractModel):
    kind: Literal["TOOL"]
    rule: Text
    tool: ToolProvenance

    @model_validator(mode="after")
    def pinned(self):
        if not self.tool.version or not self.tool.config_sha256:
            raise ValueError("Exact tool version and configuration are required")
        return self


class Generated(ContractModel):
    kind: Literal["MODEL"]
    model: ModelProvenance


class Proposal(ContractModel):
    """Unvalidated proposal. Offsets are half-open Unicode scalar positions in V0."""

    schema_version: Literal["2.0.0"]
    scope: Scope
    selection_id: Identifier
    job_id: Identifier
    finding_ids: Annotated[list[Identifier], Field(min_length=1)]
    targets: Annotated[list[Target], Field(min_length=1)]
    origin: Annotated[Deterministic | Generated, Field(discriminator="kind")]
    diff_sha256: Sha256

    @model_validator(mode="after")
    def unambiguous(self):
        if (
            self.finding_ids != sorted(set(self.finding_ids))
            or not self.selection_id.startswith("selection:")
            or not self.job_id.startswith("job:")
            or any(not item.startswith("finding:") for item in self.finding_ids)
        ):
            raise ValueError("Invalid job membership")
        previous = None
        seen = set()
        for target in self.targets:
            if (
                target.start >= target.end
                or target.location_id in seen
                or not target.location_id.startswith("location:")
                or (target.symbol_id is not None and not target.symbol_id.startswith("symbol:"))
            ):
                raise ValueError("Ambiguous patch range")
            if target.symbol_id is None and len(self.targets) != 1:
                raise ValueError("File fix must be isolated")
            if previous and (
                previous.path > target.path
                or (
                    previous.path == target.path
                    and (previous.end > target.start or previous.file_sha256 != target.file_sha256)
                )
            ):
                raise ValueError("Conflicting patch targets")
            seen.add(target.location_id)
            previous = target
        return self


def read_proposal(raw: bytes, *, negotiated: str) -> PatchCandidate | Proposal:
    if negotiated == "1.0.0":
        return PatchCandidate.model_validate_json(raw)
    if negotiated == VERSION:
        return Proposal.model_validate_json(raw)
    raise ValueError("Unsupported patch version")
