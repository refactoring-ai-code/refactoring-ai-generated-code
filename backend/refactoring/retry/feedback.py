"""Allowlisted failure evidence for the ledger and the correction prompt."""

from dataclasses import dataclass
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from backend.core.schemas.models import BehaviorStatus, Identifier, QualityOutcome, SecurityStatus
from backend.refactoring.providers import Failure

Reason = Literal[
    "BUILD_FAILED", "BUILD_UNVERIFIED", "REGRESSION", "COVERAGE_LOSS", "TARGET_NOT_IMPROVED",
    "NEW_QUALITY_FINDINGS", "NEW_SECURITY_FINDINGS", "BEHAVIOR_UNVERIFIED",
    "QUALITY_NOT_COMPARABLE", "COVERAGE_UNVERIFIED", "SECURITY_UNVERIFIED",
    "PATCH_CONTRACT_INVALID", "PATCH_ARTIFACT_INVALID", "PATCH_SCOPE_INVALID",
    "PATCH_SOURCE_INVALID", "PATCH_DIFF_INVALID", "PATCH_FILE_HASHES_INVALID",
    "PATCH_APPLY_FAILED",
    "INVALID_PATCH", "INVALID_RESPONSE", "VALIDATION_REJECTED", "VALIDATION_UNAVAILABLE",
    "V0_OR_WORKSPACE_INTEGRITY", "FROZEN_SUITE_OUTSIDE_POLICY",
    "VALIDATION_INPUT_OR_TOOL_UNAVAILABLE", "RUN_PRECONDITION_FAILED",
    "SANDBOX_NOT_CONFIGURED", "GENERATION_PRECONDITION_FAILED", "GENERATION_INTERRUPTED",
    "TRANSPORT_UNAVAILABLE",
]
_REASON_CODES = frozenset(get_args(Reason))


class Feedback(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reasons: tuple[Reason, ...] = Field(min_length=1, max_length=12)
    build: BehaviorStatus = "UNVERIFIED"
    behavior: BehaviorStatus = "UNVERIFIED"
    quality: QualityOutcome = "NOT_COMPARABLE"
    security: SecurityStatus = "NOT_RUN"
    validation_id: Identifier | None = None
    evidence_ids: tuple[Identifier, ...] = Field(default=(), max_length=16)

    def for_provider(self) -> dict:
        return self.model_dump(mode="json", exclude={"validation_id", "evidence_ids"})


def validation_feedback(outcome) -> Feedback:
    result = outcome.validation
    reasons = tuple(dict.fromkeys(reason for reason in outcome.reasons if reason in _REASON_CODES))
    if not reasons:
        reasons = (
            "VALIDATION_REJECTED" if outcome.applicability == "REJECTED"
            else "VALIDATION_UNAVAILABLE",
        )
    if result is None:
        return Feedback(reasons=reasons[:12])
    refs = tuple(dict.fromkeys((*result.evidence_ids, *result.security_evidence_ids)))[:16]
    return Feedback(
        reasons=reasons[:12], build=result.build_status, behavior=result.behavior_status,
        quality=result.quality_outcome, security=result.security_status,
        validation_id=result.id, evidence_ids=refs,
    )


@dataclass(frozen=True, slots=True)
class GenerationAttempt:
    id: str
    number: int
    previous: Feedback | None


class TransportFailure(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: Failure
    status: int | None = Field(default=None, ge=100, le=599)
    retry_after: int | None = Field(default=None, ge=0, le=9_999_999)
