"""Validate one F10 patch independently of generation and combined validation."""

from dataclasses import dataclass, field
from hashlib import sha256
from uuid import uuid4

import rfc8785
from sqlalchemy.exc import SQLAlchemyError

from backend.analyzers.quality.runner import QualityAnalyzer
from backend.core.schemas.models import (
    Artifact,
    Confidence,
    ContractBundle,
    Evidence,
    IssueSelection,
    Metric,
    PatchCandidate,
    SourceLocation,
    TestResult,
    ValidationResult,
)
from backend.core.schemas.validation import ContractViolation, PatchPolicy, validate_bundle
from backend.core.workflow import utc_now
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.validation.sandbox.service import SandboxWorker, _verified_workspace

from .analysis import Measurements, measure_quality, measure_security
from .pilot import JavaPilot, execute_pilot
from .workspace import ApplyUnavailable, InvalidCandidate, apply_candidate, manifest_bytes


@dataclass(frozen=True)
class CandidateOutcome:
    applicability: str
    reasons: tuple[str, ...]
    bundle: ContractBundle | None = None
    validation: ValidationResult | None = None
    candidate: PatchCandidate | None = None
    facts: dict = field(default_factory=dict)
    artifact_payloads: dict[str, bytes] = field(default_factory=dict, repr=False)


@dataclass
class Regression:
    build: str = "UNVERIFIED"
    behavior: str = "UNVERIFIED"
    reason: str | None = "PILOT_OR_FROZEN_SUITE_UNAVAILABLE"
    execution: str = "UNAVAILABLE"
    test_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    coverage_reason: str | None = "COVERAGE_UNAVAILABLE"
    facts: dict = field(default_factory=dict)


def _run_regression(worker, pilot, base, candidate, identity, data) -> Regression:
    scope = identity["scope"]
    subject = identity["subject_sha256"]
    if pilot is None:
        return Regression()
    try:
        before, after = pilot.prepare(base, candidate)
    except (SnapshotCorrupt, ValueError, KeyError):
        return Regression(reason="FROZEN_OR_PILOT_INTEGRITY", execution="NOT_RUN")

    def run(files, operation, *, baseline=False):
        evaluated = scope.baseline_sha256 if baseline else subject
        result, proof, coverage, receipt = execute_pilot(
            worker.runtime, scope, files, pilot.frozen, operation, subject=evaluated,
            baseline=baseline,
        )
        for record in proof.bundle.records:
            if isinstance(record, (Evidence, Metric, TestResult)):
                data.records.append(record.model_copy(update={"subject_sha256": evaluated}))
        data.artifacts.extend(proof.bundle.artifacts)
        payloads = [receipt, *(rfc8785.dumps(proof.facts[key]) for key in (operation, "coverage")
                               if key in proof.facts and proof.facts[key] is not None)]
        if operation == "test":
            payloads.append(rfc8785.dumps(proof.facts["test"]))
        by_hash = {sha256(payload).hexdigest(): payload for payload in payloads}
        for artifact in proof.bundle.artifacts:
            if artifact.sha256 in by_hash:
                data.payloads[artifact.id] = by_hash[artifact.sha256]
        return result, proof.facts, coverage

    build, build_facts, _ = run(after, "build")
    build_state = (
        "PASSED" if build.status == "COMPLETED" and build.container_exit_code == 0
        and build.environment_sha256 and build.reason == "COMMAND_EXITED_ZERO"
        else "FAILED" if build.status == "FAILED" and build.container_exit_code == 20
        and build.environment_sha256 and build.reason == "COMMAND_EXITED_NONZERO"
        else "UNVERIFIED"
    )
    facts = {"build": build_facts["build"]}
    if build_state != "PASSED":
        return Regression(
            build=build_state, reason=build.reason, facts=facts,
            execution="UNAVAILABLE" if build.status == "COMPLETED" else build.status,
        )
    original, original_facts, baseline_coverage = run(before, "test", baseline=True)
    trial, trial_facts, coverage = run(after, "test")
    facts.update(
        baseline_tests=original_facts["test"], candidate_tests=trial_facts["test"],
        baseline_coverage=original_facts["coverage"], candidate_coverage=trial_facts["coverage"],
        build_environment=build.environment_sha256,
        baseline_environment=original.environment_sha256,
        candidate_environment=trial.environment_sha256,
    )
    tests = [item for item in data.records if isinstance(item, TestResult)
             and item.subject_sha256 == subject]
    comparable = (
        build.environment_sha256 == original.environment_sha256 == trial.environment_sha256
        and original_facts["test"]["outcome"] == "PASSED"
    )
    outcome = trial_facts["test"]["outcome"] if comparable else "UNVERIFIED"
    reason = None if outcome == "PASSED" else (
        "REGRESSION" if outcome == "FAILED" else (
            trial_facts["test"]["reason"] if comparable else "BASELINE_COMPARISON_UNVERIFIED"
        )
    )
    coverage_reason = "COVERAGE_NOT_COMPARABLE"
    if (
        comparable and baseline_coverage.percent is not None and coverage.percent is not None
        and baseline_coverage.files == coverage.files
    ):
        coverage_reason = (
            "COVERAGE_LOSS" if coverage.percent < baseline_coverage.percent else None
        )
    facts["coverage_reason"] = coverage_reason
    return Regression(
        build_state, outcome, reason or ("TESTS_UNVERIFIED" if outcome == "UNVERIFIED" else None),
        "COMPLETED" if comparable and outcome != "UNVERIFIED" else "UNAVAILABLE",
        tuple(test.id for test in tests), tuple(eid for test in tests for eid in test.evidence_ids),
        coverage_reason, facts,
    )


class CandidateValidator:
    """The trusted dispatcher supplies the bounded patch policy and analyzed Java scope."""

    def __init__(self, sandbox: SandboxWorker, quality: QualityAnalyzer | None = None):
        self.sandbox = sandbox
        self.quality = quality or QualityAnalyzer()

    def validate(
        self, *, actor_id: str, baseline: ContractBundle, draft: PatchDraft, policy: PatchPolicy,
        quality_paths: tuple[str, ...], pilot: JavaPilot | None = None, limits: Limits = Limits(),
    ) -> CandidateOutcome:
        candidate = draft.candidate
        scope = baseline.scope
        try:
            submitted = validate_bundle(baseline.model_copy(update={
                "records": [*baseline.records, candidate],
                "attempts": [*baseline.attempts, draft.attempt],
                "artifacts": [*baseline.artifacts, draft.artifact],
            }), patch_policy=policy)
        except ContractViolation:
            return CandidateOutcome("REJECTED", ("PATCH_CONTRACT_INVALID",))
        selection = next(
            item for item in submitted.records
            if isinstance(item, IssueSelection) and item.id == candidate.selection_id
        )
        if actor_id != selection.actor_id:
            return CandidateOutcome("UNVERIFIED", ("RUN_PRECONDITION_FAILED",))
        if not self.sandbox.consent_version:
            return CandidateOutcome("UNVERIFIED", ("SANDBOX_NOT_CONFIGURED",))
        snapshots = self.sandbox.snapshots
        try:
            metadata = snapshots.describe(actor_id, scope.version_id)
            if not self.sandbox._authorized(actor_id, scope, metadata):
                return CandidateOutcome("UNVERIFIED", ("RUN_PRECONDITION_FAILED",))
            if pilot and pilot.frozen.suite not in policy.expected_test_suites:
                return CandidateOutcome("REJECTED", ("FROZEN_SUITE_OUTSIDE_POLICY",))
            with (
                snapshots.workspace(actor_id, scope.version_id, "candidate") as v0,
                snapshots.workspace(actor_id, scope.version_id, "candidate") as derivative,
            ):
                if v0.baseline_sha256 != scope.baseline_sha256 or (
                    derivative.baseline_sha256 != scope.baseline_sha256
                ):
                    raise SnapshotCorrupt("V0_MISMATCH")
                entries = metadata["manifest"]["files"]
                before, source_hash = _verified_workspace(v0.path, entries)
                _, derivative_hash = _verified_workspace(derivative.path, entries)
                if source_hash != derivative_hash or any(
                    file.path not in before or sha256(before[file.path]).hexdigest() != file.sha256
                    for file in policy.expected_files
                ):
                    raise SnapshotCorrupt("BASELINE_HASH_MISMATCH")
                outputs = apply_candidate(derivative.path, before, draft, policy, limits)
                return self._measure(
                    submitted, policy, candidate, before, outputs, v0.path, derivative.path,
                    metadata, tuple(sorted(set(quality_paths))), pilot,
                )
        except InvalidCandidate as error:
            return CandidateOutcome("REJECTED", (str(error),))
        except (ApplyUnavailable, OSError, SnapshotUnavailable, SQLAlchemyError):
            return CandidateOutcome("UNVERIFIED", ("VALIDATION_INPUT_OR_TOOL_UNAVAILABLE",))
        except SnapshotCorrupt:
            return CandidateOutcome("REJECTED", ("V0_OR_WORKSPACE_INTEGRITY",))

    def _measure(
        self, submitted, policy, candidate, before, after, baseline_root, candidate_root,
        metadata, quality_paths, pilot,
    ) -> CandidateOutcome:
        manifest = manifest_bytes(after)
        subject = sha256(manifest).hexdigest()
        identity = {
            "schema_version": "1.0.0", "scope": submitted.scope,
            "subject_sha256": subject, "recorded_at": utc_now(),
        }
        artifact = Artifact(
            id=f"artifact:{subject}", sha256=subject, media_type="application/json",
            redaction="NO_SENSITIVE_CONTENT",
        )
        data = Measurements(artifacts=[artifact], payloads={artifact.id: manifest})
        regression = _run_regression(self.sandbox, pilot, before, after, identity, data)
        records = {record.id: record for record in submitted.records}
        target = records[candidate.target_finding_id]
        quality = measure_quality(
            data, self.quality, baseline_root, candidate_root, quality_paths, target,
            [item for item in (records[id_] for id_ in target.location_ids)
             if isinstance(item, SourceLocation)], before, identity,
            [record for record in submitted.records if isinstance(record, Metric)],
        )
        security = measure_security(data, metadata, before, after, identity)
        result = ValidationResult(
            **identity, id=f"validation:{uuid4().hex}", kind="ValidationResult",
            candidate_ids=[candidate.id], validation_scope="CANDIDATE",
            workspace_kind="CANDIDATE_DERIVATIVE", workspace_manifest_artifact_id=artifact.id,
            execution_status=regression.execution, build_status=regression.build,
            behavior_status=regression.behavior, behavior_reason=regression.reason,
            quality_outcome=quality.outcome, quality_reason=quality.reason,
            security_status=security.status, security_reason=security.reason,
            security_execution_status=security.execution,
            security_evidence_ids=list(security.evidence_ids),
            security_finding_ids=list(security.finding_ids),
            test_result_ids=list(regression.test_ids), metric_ids=list(quality.metric_ids),
            evidence_ids=list(regression.evidence_ids),
            reason=None if regression.execution == "COMPLETED" else regression.reason,
        )
        rejected = tuple(reason for condition, reason in (
            (regression.build == "FAILED", "BUILD_FAILED"),
            (regression.behavior == "FAILED", "REGRESSION"),
            (regression.coverage_reason == "COVERAGE_LOSS", "COVERAGE_LOSS"),
            (quality.outcome in {"UNCHANGED", "WORSE"}, "TARGET_NOT_IMPROVED"),
            (quality.new_findings > 0, "NEW_QUALITY_FINDINGS"),
            (bool(security.new_finding_ids), "NEW_SECURITY_FINDINGS"),
        ) if condition)
        uncertain = tuple(reason for condition, reason in (
            (regression.behavior == "UNVERIFIED", "BEHAVIOR_UNVERIFIED"),
            (quality.outcome == "NOT_COMPARABLE", "QUALITY_NOT_COMPARABLE"),
            (regression.coverage_reason not in {None, "COVERAGE_LOSS"}, "COVERAGE_UNVERIFIED"),
            (security.status not in {"CLEAN", "FINDINGS"}, "SECURITY_UNVERIFIED"),
        ) if condition)
        applicability = "REJECTED" if rejected else "UNVERIFIED" if uncertain else "APPLICABLE"
        reasons = rejected + uncertain
        updated = candidate.model_copy(update={
            "output_snapshot_sha256": subject, "output_manifest_artifact_id": artifact.id,
            "output_snapshot_reason": None, "validation_ids": [result.id],
            "behavior_status": result.behavior_status, "quality_outcome": result.quality_outcome,
            "security_status": result.security_status, "security_finding_ids": (
                result.security_finding_ids
            ),
            "applicability": applicability, "rejection_reasons": list(reasons),
            "confidence": Confidence(value=None, reason="Candidate validation evidence recorded."),
        })
        artifacts = {item.id: item for item in [*submitted.artifacts, *data.artifacts]}
        completed = validate_bundle(submitted.model_copy(update={
            "files": [*submitted.files, *data.files],
            "artifacts": list(artifacts.values()),
            "records": [*(item for item in submitted.records if item.id != candidate.id),
                        *data.records, updated, result],
        }), patch_policy=policy)
        facts = {
            **regression.facts, "new_quality_findings": quality.new_findings,
            "new_security_finding_ids": security.new_finding_ids,
            "coverage": regression.coverage_reason,
        }
        return CandidateOutcome(applicability, reasons, completed, result, updated, facts,
                                data.payloads)
