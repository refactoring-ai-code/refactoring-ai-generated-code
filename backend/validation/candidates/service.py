"""Validate one F10 patch independently of generation and combined validation."""

import json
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
from backend.core.schemas.patch_jobs import ToolCandidate
from backend.core.schemas.validation import (
    ContractViolation,
    PatchPolicy,
    canonical_sha256,
    validate_patch_bundle,
)
from backend.core.workflow import utc_now
from backend.language_adapters.cpp.sandbox import CppUnavailable, collect_cpp, observe_cpp, plan_cpp
from backend.language_adapters.csharp.sandbox import (
    CSharpUnavailable,
    collect_csharp,
    observe_csharp,
    plan_csharp,
)
from backend.language_adapters.go.sandbox import GoUnavailable, collect_go, observe_go, plan_go
from backend.language_adapters.router import Component, route
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.validation.sandbox.service import (
    FrozenTests,
    SandboxWorker,
    _encode,
    _outcome,
    _verified_workspace,
)

from .analysis import Measurements, Quality, measure_quality, measure_security
from .pilot import JavaPilot, execute_pilot
from .scripts import ScriptPilot, script_pair, script_quality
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


@dataclass(frozen=True)
class CSharpPilot:
    component: Component
    frozen: FrozenTests


@dataclass(frozen=True)
class GoPilot:
    component: Component
    frozen: FrozenTests


@dataclass(frozen=True)
class CppPilot:
    component: Component
    frozen: FrozenTests


def _run_sealed_regression(worker, pilot, before, after, identity, data):
    go = isinstance(pilot, GoPilot)
    if isinstance(pilot, CppPilot):
        plan_input, observe, collect = plan_cpp, observe_cpp, collect_cpp
        report_options, build_tool = {"collect_cpp_reports": True}, "cmake"
        profile_reason = "CPP_INPUT_OR_FROZEN_INTEGRITY"
    elif go:
        plan_input, observe, collect = plan_go, observe_go, collect_go
        report_options, build_tool = {"collect_go_reports": True}, "go-build"
        profile_reason = "GO_INPUT_OR_FROZEN_INTEGRITY"
    else:
        plan_input, observe, collect = plan_csharp, observe_csharp, collect_csharp
        report_options, build_tool = {"collect_csharp_reports": True}, "dotnet-sdk"
        profile_reason = "CSHARP_INPUT_OR_FROZEN_INTEGRITY"
    scope = identity["scope"]
    subject = identity["subject_sha256"]
    suite = pilot.frozen.suite
    try:
        initial = plan_input(pilot.component, before, pilot.frozen.verify(before))
        changed = plan_input(pilot.component, after, pilot.frozen.verify(after))
        if (set(before) != set(after) or any(
            before[path] != after[path] and path not in initial.sources.values() for path in before
        ) or (initial.module_sha256 != changed.module_sha256 if go else
              initial.project_sha256 != changed.project_sha256)
            or initial.lock_sha256 != changed.lock_sha256
            or initial.config_sha256 != changed.config_sha256
            or json.loads(pilot.frozen.manifest).get("case_ids") != suite.case_ids):
            raise SnapshotCorrupt("Derivative changed inputs outside its sealed source scope.")
    except (GoUnavailable, CppUnavailable) as error:
        return Regression(reason=str(error), execution="NOT_RUN")
    except (SnapshotCorrupt, CSharpUnavailable, KeyError, ValueError):
        return Regression(reason=profile_reason, execution="NOT_RUN")

    def run(plan, operation, evaluated):
        command = plan.command(operation)
        command_sha = canonical_sha256(list(command))
        hashes = {path: sha256(raw).hexdigest() for path, raw in plan.files.items()}
        request = _encode(command, plan.files, hashes, **report_options)
        result = worker.runtime.execute(request, **report_options)
        facts = observe(result, plan, suite, operation)
        outcome = _outcome(scope, operation, result, command_sha, evaluated,
                           canonical_sha256(hashes), suite.sha256,
                           behavior_status=facts["test"]["outcome"])
        evidence = collect(outcome.evidence, plan, suite, operation, command_sha, facts)
        items = [record for record in evidence.bundle.records
                 if isinstance(record, (Evidence, Metric, TestResult))]
        data.records.extend(items)
        data.artifacts.extend(evidence.bundle.artifacts)
        payloads = {sha256(raw).hexdigest(): raw for raw in (outcome.receipt, rfc8785.dumps(facts))}
        for artifact in evidence.bundle.artifacts:
            if artifact.sha256 in payloads:
                data.payloads[artifact.id] = payloads[artifact.sha256]
        return result, facts, items

    build, built, build_records = run(changed, "build", subject)
    build_state = built["build"]["status"]
    if build_state != "PASSED":
        return Regression(build=build_state, reason=built["reason"], facts={"build": built},
                          execution="FAILED" if build_state == "FAILED" else "UNAVAILABLE")
    if go and built["vet"]["status"] != "PASSED":
        return Regression(build="PASSED", reason="GO_VET_NOT_PASSED", facts={"build": built})
    original, base_facts, _ = run(initial, "test", scope.baseline_sha256)
    trial, trial_facts, trial_records = run(changed, "test", subject)
    baseline_coverage, candidate_coverage = base_facts["coverage"], trial_facts["coverage"]
    comparable = bool(build.environment_sha256) and (
        build.environment_sha256 == original.environment_sha256 == trial.environment_sha256
        and base_facts["test"]["outcome"] == "PASSED"
    )
    behavior = trial_facts["test"]["outcome"] if comparable else "UNVERIFIED"
    coverage_reason = "COVERAGE_NOT_COMPARABLE"
    if (comparable and baseline_coverage["percent"] is not None
        and candidate_coverage["percent"] is not None
        and baseline_coverage["paths"] == candidate_coverage["paths"]):
        if candidate_coverage["percent"] < baseline_coverage["percent"]:
            coverage_reason = "COVERAGE_LOSS"
        else:
            coverage_reason = None
    test_records = [record for record in trial_records if isinstance(record, TestResult)]
    build_proofs = [record.id for record in build_records
                    if isinstance(record, Evidence) and record.tool.tool_id == build_tool]
    return Regression(
        build="PASSED", behavior=behavior,
        reason=None if behavior == "PASSED" else (trial_facts["reason"] if comparable
                                                 else "BASELINE_COMPARISON_UNVERIFIED"),
        execution="COMPLETED" if behavior != "UNVERIFIED" else "UNAVAILABLE",
        test_ids=tuple(r.id for r in test_records),
        evidence_ids=tuple(build_proofs + [eid for r in test_records for eid in r.evidence_ids]),
        coverage_reason=coverage_reason,
        facts={"build": built, "baseline_tests": base_facts, "candidate_tests": trial_facts},
    )


def _script_regression(worker, pilot, metadata, before, after, identity, data):
    try:
        (original, left), (trial, right), compilation = script_pair(
            worker.runtime, pilot, metadata, identity["scope"], before, after,
            identity["subject_sha256"],
        )
    except (ValueError, KeyError, SnapshotCorrupt):
        return Regression(reason="SCRIPT_SUITE_UNVERIFIED")
    for receipt, proof in ((original, left), (trial, right)):
        # The baseline test/metric identifiers are deterministic and already
        # belong to Gate 1. Keep the new Docker receipt for the comparison run.
        bundle = receipt.evidence if receipt is original else proof.bundle
        data.records.extend(r for r in bundle.records
                            if isinstance(r, (Evidence, TestResult, Metric)))
        data.artifacts.extend(bundle.artifacts)
        data.payloads[receipt.evidence.records[0].artifact_id] = receipt.receipt
    if (not original.result.environment_sha256
            or original.result.environment_sha256 != trial.result.environment_sha256
            or left.facts["test"]["outcome"] != "PASSED"):
        return Regression(reason="BASELINE_COMPARISON_UNVERIFIED")
    initial, current = (p.facts["coverage"]["percent"] for p in (left, right))
    coverage = "COVERAGE_NOT_COMPARABLE"
    if initial is not None and current is not None:
        coverage = "COVERAGE_LOSS" if current < initial else None
    behavior = right.facts["test"]["outcome"]
    tests = [r for r in right.bundle.records if isinstance(r, TestResult)]
    build_ids = []
    build = right.facts.get("build", {}).get("status", "UNVERIFIED")
    if compilation is not None:
        result = compilation.result
        if (not result.environment_sha256 or result.image_id != trial.result.image_id
                or compilation.evidence is None):
            return Regression(reason="BUILD_UNVERIFIED")
        proof = compilation.evidence.records[0]
        data.records.append(proof)
        data.artifacts.extend(compilation.evidence.artifacts)
        data.payloads[proof.artifact_id] = compilation.receipt
        build_ids.append(proof.id)
        if result.status == "COMPLETED" and result.container_exit_code == 0:
            build = "PASSED"
        elif result.reason == "COMMAND_EXITED_NONZERO":
            build = "FAILED"
    return Regression(
        build=build, behavior=behavior, execution="COMPLETED",
        reason=None if behavior == "PASSED" else "REGRESSION" if behavior == "FAILED"
        else "TESTS_UNVERIFIED",
        coverage_reason=coverage, test_ids=tuple(r.id for r in tests),
        evidence_ids=(*build_ids, *(eid for t in tests for eid in t.evidence_ids)),
        facts={"baseline": left.facts, "candidate": right.facts},
    )


class CandidateValidator:
    """The trusted dispatcher supplies a bounded patch policy and analyzed scope."""

    def __init__(self, sandbox: SandboxWorker, quality: QualityAnalyzer | None = None):
        self.sandbox = sandbox
        self.quality = quality or QualityAnalyzer()

    def validate(
        self, *, actor_id: str, baseline: ContractBundle, draft: PatchDraft, policy: PatchPolicy,
        quality_paths: tuple[str, ...], pilot: JavaPilot | None = None, limits: Limits = Limits(),
        csharp: CSharpPilot | None = None, go: GoPilot | None = None,
        cpp: CppPilot | None = None, script: ScriptPilot | None = None,
    ) -> CandidateOutcome:
        candidate = draft.candidate
        scope = baseline.scope
        try:
            submitted = validate_patch_bundle(baseline.model_copy(update={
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
        if draft.members and (
            draft.members[0] != candidate.target_finding_id
            or len(set(draft.members)) != len(draft.members)
            or not set(draft.members) <= set(selection.selected_finding_ids)
            or candidate.job_id != "job:" + canonical_sha256(["F15", selection.id, draft.members])
        ):
            return CandidateOutcome("REJECTED", ("PATCH_CONTRACT_INVALID",))
        if not self.sandbox.consent_version:
            return CandidateOutcome("UNVERIFIED", ("SANDBOX_NOT_CONFIGURED",))
        snapshots = self.sandbox.snapshots
        try:
            metadata = snapshots.describe(actor_id, scope.version_id)
            if not self.sandbox._authorized(actor_id, scope, metadata):
                return CandidateOutcome("UNVERIFIED", ("RUN_PRECONDITION_FAILED",))
            if sum(item is not None for item in (pilot, csharp, go, cpp, script)) > 1:
                return CandidateOutcome("REJECTED", ("MULTIPLE_EXECUTION_PROFILES",))
            if script is not None and (
                script.frozen.suite not in policy.expected_test_suites
                or script.component not in route(metadata["manifest"]).components
            ):
                return CandidateOutcome("REJECTED", ("SCRIPT_COMPONENT_OR_SUITE_UNVERIFIED",))
            if csharp is not None and (
                csharp.frozen.suite not in policy.expected_test_suites
                or csharp.component not in route(metadata["manifest"]).components
            ):
                return CandidateOutcome("REJECTED", ("CSHARP_COMPONENT_OR_SUITE_UNVERIFIED",))
            if go is not None and (
                go.frozen.suite not in policy.expected_test_suites
                or go.component not in route(metadata["manifest"]).components
            ):
                return CandidateOutcome("REJECTED", ("GO_COMPONENT_OR_SUITE_UNVERIFIED",))
            if cpp is not None and (
                cpp.frozen.suite not in policy.expected_test_suites
                or cpp.component not in route(metadata["manifest"]).components
            ):
                return CandidateOutcome("REJECTED", ("CPP_COMPONENT_OR_SUITE_UNVERIFIED",))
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
                if isinstance(candidate, ToolCandidate):
                    from backend.refactoring.context.gate1 import ApprovedSelection
                    from backend.refactoring.job_proposal import tool_correction
                    from backend.refactoring.providers import GenerationFailed

                    try:
                        expected, diff, edits = tool_correction(
                            ApprovedSelection(baseline, selection, before),
                            candidate.target_finding_id, {},
                        )
                    except (GenerationFailed, ContractViolation):
                        return CandidateOutcome("REJECTED", ("TOOL_FIX_UNVERIFIED",))
                    if (expected != candidate.proposal or expected != draft.proposal
                            or diff != draft.diff or edits != candidate.changed_files):
                        return CandidateOutcome("REJECTED", ("TOOL_FIX_UNVERIFIED",))
                outputs = apply_candidate(derivative.path, before, draft, policy, limits)
                return self._measure(
                    submitted, policy, candidate, before, outputs, v0.path, derivative.path,
                    metadata, tuple(sorted(set(quality_paths))), pilot,
                    csharp or go or cpp or script, draft.members,
                )
        except InvalidCandidate as error:
            return CandidateOutcome("REJECTED", (str(error),))
        except (ApplyUnavailable, OSError, SnapshotUnavailable, SQLAlchemyError):
            return CandidateOutcome("UNVERIFIED", ("VALIDATION_INPUT_OR_TOOL_UNAVAILABLE",))
        except SnapshotCorrupt:
            return CandidateOutcome("REJECTED", ("V0_OR_WORKSPACE_INTEGRITY",))

    def _measure(
        self, submitted, policy, candidate, before, after, baseline_root, candidate_root,
        metadata, quality_paths, pilot, sealed, members=(),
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
        if isinstance(sealed, ScriptPilot):
            regression = _script_regression(
                self.sandbox, sealed, metadata, before, after, identity, data,
            )
        elif sealed is not None:
            regression = _run_sealed_regression(self.sandbox, sealed, before, after, identity, data)
        else:
            regression = _run_regression(self.sandbox, pilot, before, after, identity, data)
        records = {record.id: record for record in submitted.records}
        results = []
        for identifier in members or (candidate.target_finding_id,):
            target = records[identifier]
            if isinstance(sealed, ScriptPilot):
                if len(target.location_ids) != 1:
                    return CandidateOutcome("UNVERIFIED", ("QUALITY_NOT_COMPARABLE",))
                results.append(script_quality(
                    data, identity, sealed.component, before, after, target,
                    records[target.location_ids[0]],
                    [record for record in submitted.records if isinstance(record, Metric)],
                ))
                continue
            results.append(measure_quality(
                data, self.quality, baseline_root, candidate_root, quality_paths, target,
                [item for item in (records[id_] for id_ in target.location_ids)
                 if isinstance(item, SourceLocation)], before, identity,
                [record for record in submitted.records if isinstance(record, Metric)],
                cpp_component=sealed.component if isinstance(sealed, CppPilot) else None,
                cpp_runtime=self.sandbox.runtime if isinstance(sealed, CppPilot) else None,
            ))
        worst = min(results, key=lambda item: (
            "WORSE", "UNCHANGED", "NOT_COMPARABLE", "IMPROVED",
        ).index(item.outcome))
        quality = Quality(
            worst.outcome, worst.reason,
            tuple(metric for result in results for metric in result.metric_ids),
            max(result.new_findings for result in results),
        )
        security = measure_security(
            data, metadata, before, after, identity,
            sealed.component.language if isinstance(sealed, ScriptPilot) else None,
        )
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
            (regression.build not in {"FAILED", "PASSED"}, "BUILD_UNVERIFIED"),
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
        completed = validate_patch_bundle(submitted.model_copy(update={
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
