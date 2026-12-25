"""Negotiated patch proposals. Never coerce a v2 proposal into a CIR 1.0 candidate."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import (
    Artifact,
    Attempt,
    ContractModel,
    Entity,
    FileIdentity,
    Identifier,
    ModelProvenance,
    PatchCandidate,
    PathValue,
    Scope,
    Sha256,
    TestSuite,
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


class ToolCandidate(PatchCandidate):
    """A tool job has no model. Its proposal carries the measured provenance."""

    schema_version: Literal["2.0.0"]
    model: None
    proposal: Proposal

    @model_validator(mode="after")
    def verified_origin(self):
        job = self.proposal
        if (not isinstance(job.origin, Deterministic)
                or job.origin.rule != "F401" or job.origin.tool.tool_id != "ruff"
                or job.origin.tool.version != "0.17.4"
                or job.scope != self.scope or job.selection_id != self.selection_id
                or job.job_id != self.job_id or job.diff_sha256 != self.diff_sha256
                or job.finding_ids != [self.target_finding_id]
                or len(job.targets) != 1 or job.targets[0].symbol_id is not None
                or len(self.changed_files) != 1 or self.allowed_paths != [job.targets[0].path]
                or self.changed_files[0].path != job.targets[0].path
                or self.changed_files[0].before_sha256 != job.targets[0].file_sha256):
            raise ValueError("Invalid tool candidate binding.")
        return self


class ToolBundle(ContractModel):
    schema_version: Literal["2.0.0"]
    mode: Literal["INTERCHANGE"]
    scope: Scope
    files: list[FileIdentity]
    artifacts: list[Artifact]
    test_suites: list[TestSuite]
    attempts: list[Attempt]
    records: Annotated[list[ToolCandidate | Entity], Field(min_length=1)]

    @model_validator(mode="after")
    def tool_only(self):
        candidates = [r for r in self.records if isinstance(r, PatchCandidate)]
        if len(candidates) != 1 or not isinstance(candidates[0], ToolCandidate):
            raise ValueError("A tool bundle must contain one tool candidate.")
        return self
