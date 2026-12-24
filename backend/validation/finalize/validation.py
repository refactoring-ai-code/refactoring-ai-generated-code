"""Validate a fresh V0 combination and package the exact measured workspace."""

import io
import zipfile
from base64 import b64encode
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from uuid import uuid4
from xml.etree import ElementTree

from backend.analyzers.quality.normalize import parse_report
from backend.analyzers.quality.runner import QualityAnalyzer
from backend.core.schemas.models import (
    Artifact,
    ContractBundle,
    Finding,
    Metric,
    SourceLocation,
    ToolProvenance,
    ValidationResult,
)
from backend.core.schemas.validation import PatchPolicy, canonical_sha256
from backend.core.workflow import State, utc_now
from backend.refactoring.patch_manager import PatchDraft
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.validation.candidates.analysis import (
    Measurements,
    Quality,
    measure_quality,
    measure_security,
)
from backend.validation.candidates.pilot import JavaPilot
from backend.validation.candidates.profiles import quality_paths
from backend.validation.candidates.scripts import ScriptPilot, script_quality
from backend.validation.candidates.service import (
    CppPilot,
    _run_regression,
    _run_sealed_regression,
    _script_regression,
)
from backend.validation.candidates.workspace import InvalidCandidate, manifest_bytes
from backend.validation.sandbox.service import SandboxWorker, _verified_workspace

from .merge import PatchCollision, combine


@dataclass(frozen=True, repr=False)
class Result:
    state: State
    verdict: str
    reasons: tuple[str, ...]
    evidence: dict | None = None
    archive: bytes | None = field(default=None, repr=False)


@dataclass(frozen=True)
class QualityRuns:
    measurements: dict

    def run(self, root, _paths):
        return self.measurements[root]


def _observations(run, paths):
    return Counter(
        (item.rule, tuple(sorted(position.path for position in item.positions)))
        for item in parse_report(run, set(paths)).values()
    )


def _quality_paths(baseline, before):
    java_files = sorted(
        (file for file in baseline.files if file.path in before and file.path.endswith(".java")),
        key=lambda file: file.path,
    )
    all_paths = tuple(file.path for file in java_files)
    source_paths = tuple(file.path for file in java_files if not file.protected_test)
    if all_paths == source_paths:
        return source_paths

    # The intake analysis can measure frozen tests in the same Java component.
    # Use that read-only scope only when the persisted baseline measured it.
    all_scopes = {
        name: canonical_sha256({"language": "JAVA", "paths": list(all_paths), "definition": name})
        for name in ("pmd_finding_count", "cpd_duplicate_line_count")
    }
    if any(
        isinstance(record, Metric) and record.phase == "BASELINE"
        and record.measurement == "MEASURED" and record.name in all_scopes
        and record.comparison.measurement_scope_sha256 == all_scopes[record.name]
        for record in baseline.records
    ):
        return all_paths
    return source_paths


def _quality(data, analyzer, original, merged, paths, baseline, targets, before, identity):
    try:
        runs = QualityRuns({root: analyzer.run(root, paths) for root in (original, merged)})
        base = {run.tool_id: run for run in runs.run(original, paths)}
        candidate = {run.tool_id: run for run in runs.run(merged, paths)}
        if not paths or set(base) != {"pmd", "cpd"} or set(candidate) != set(base):
            return Quality(reason="STATIC_SCAN_INCOMPLETE")
        new_count = 0
        for tool, left in sorted(base.items()):
            right = candidate[tool]
            if (
                not left.version or not left.environment_sha256
                or left.provenance() != right.provenance()
                or left.environment_sha256 != right.environment_sha256
                or any(run.reason or not run.raw or sha256(run.raw).hexdigest() != run.report_sha256
                       for run in (left, right))
            ):
                return Quality(reason="STATIC_SCAN_INCOMPLETE")
            existing = _observations(left, paths)
            observed = _observations(right, paths)
            added = sum((observed - existing).values())
            new_count += added
            data.proof(identity, "combined-static", ToolProvenance(**right.provenance()), {
                "baseline_report_sha256": left.report_sha256,
                "combined_report_sha256": right.report_sha256,
                "baseline_findings": sum(existing.values()),
                "combined_findings": sum(observed.values()),
                "new_findings": added,
                "environment_sha256": right.environment_sha256,
            })
    except (ElementTree.ParseError, KeyError, OSError, ValueError):
        return Quality(reason="STATIC_SCAN_INCOMPLETE")

    records = {record.id: record for record in baseline.records}
    metrics = [record for record in baseline.records if isinstance(record, Metric)]
    results = []
    for finding_id in targets:
        finding = records[finding_id]
        if not isinstance(finding, Finding):
            return Quality(reason="STATIC_TARGET_UNAVAILABLE")
        results.append(measure_quality(
            data, runs, original, merged, paths, finding,
            [records[item] for item in finding.location_ids
             if isinstance(records.get(item), SourceLocation)],
            before, identity, metrics,
        ))
    if any(result.outcome == "NOT_COMPARABLE" for result in results):
        return Quality(reason="STATIC_TARGET_NOT_COMPARABLE")
    outcomes = {result.outcome for result in results}
    if "WORSE" in outcomes:
        outcome = "WORSE"
    else:
        outcome = "IMPROVED" if "IMPROVED" in outcomes else "UNCHANGED"
    reason = None if outcomes == {"IMPROVED"} else "COMBINED_TARGET_NOT_IMPROVED"
    return Quality(outcome, reason, tuple(item for result in results for item in result.metric_ids),
                   new_count)


def _archive(files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for path, payload in sorted(files.items()):
            info = zipfile.ZipInfo(path)
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            archive.writestr(info, payload)
    return output.getvalue()


class CombinedValidator:
    def __init__(self, worker: SandboxWorker, quality: QualityAnalyzer | None = None):
        self.worker = worker
        self.quality = quality if quality is not None else QualityAnalyzer()

    def validate(self, actor: str, baseline: ContractBundle, drafts: tuple[PatchDraft, ...],
                 pilot: JavaPilot) -> Result:
        scope = baseline.scope
        snapshots = self.worker.snapshots
        try:
            metadata = snapshots.describe(actor, scope.version_id)
            if not self.worker._authorized(actor, scope, metadata):
                return Result(State.UNVERIFIED, "INCOMPLETE", ("DYNAMIC_CONSENT_UNAVAILABLE",))
            inventory = metadata["manifest"]["files"]
            with (
                snapshots.workspace(actor, scope.version_id, "final") as original,
                snapshots.workspace(actor, scope.version_id, "final") as combined,
            ):
                if original.baseline_sha256 != scope.baseline_sha256 or (
                    combined.baseline_sha256 != scope.baseline_sha256
                ):
                    raise SnapshotCorrupt("BASELINE_MISMATCH")
                before, initial = _verified_workspace(original.path, inventory)
                _, copy = _verified_workspace(combined.path, inventory)
                if initial != copy:
                    raise SnapshotCorrupt("BASELINE_MISMATCH")
                after = combine(combined.path, before, drafts, PatchPolicy(
                    scope, (), tuple(baseline.files), tuple(baseline.test_suites),
                ))
                result = self._measure(
                    baseline, drafts, pilot, metadata, before, after, original.path, combined.path,
                )
                _, original_after = _verified_workspace(original.path, inventory)
                final_inventory = [
                    {"path": path, "sha256": sha256(raw).hexdigest(), "size": len(raw)}
                    for path, raw in after.items()
                ]
                _verified_workspace(combined.path, final_inventory)
                if original_after != initial:
                    raise SnapshotCorrupt("BASELINE_MISMATCH")
                if isinstance(pilot, JavaPilot):
                    pilot.prepare(before, after)
                else:
                    pilot.frozen.verify(before)
                    pilot.frozen.verify(after)
                return result
        except PatchCollision:
            return Result(State.MERGE_CONFLICT, "CONFLICT", ("PATCH_COLLISION",))
        except (SnapshotCorrupt, InvalidCandidate, KeyError, ValueError):
            return Result(State.UNVERIFIED, "INCOMPLETE", ("SOURCE_OR_FROZEN_INTEGRITY",))
        except (OSError, SnapshotUnavailable):
            return Result(State.UNVERIFIED, "INCOMPLETE", ("VALIDATION_INPUT_UNAVAILABLE",))

    def _measure(self, baseline, drafts, pilot, metadata, before, after, original, combined):
        manifest = manifest_bytes(after)
        subject = sha256(manifest).hexdigest()
        identity = {
            "schema_version": "1.0.0", "scope": baseline.scope,
            "subject_sha256": subject, "recorded_at": utc_now(),
        }
        artifact = Artifact(
            id=f"artifact:{subject}", sha256=subject, media_type="application/json",
            redaction="NO_SENSITIVE_CONTENT",
        )
        data = Measurements(artifacts=[artifact], payloads={artifact.id: manifest})
        targets = [target for draft in drafts
                   for target in (draft.members or (draft.candidate.target_finding_id,))]
        if isinstance(pilot, JavaPilot):
            regression = _run_regression(self.worker, pilot, before, after, identity, data)
            quality = _quality(
                data, self.quality, original, combined, _quality_paths(baseline, before),
                baseline, targets, before, identity,
            )
        else:
            if isinstance(pilot, ScriptPilot):
                regression = _script_regression(
                    self.worker, pilot, metadata, before, after, identity, data,
                )
            else:
                regression = _run_sealed_regression(
                    self.worker, pilot, before, after, identity, data,
                )
            records = {item.id: item for item in baseline.records}
            metrics = [item for item in baseline.records if isinstance(item, Metric)]
            observations = []
            for identifier in targets:
                target = records[identifier]
                locations = [records[key] for key in target.location_ids]
                if isinstance(pilot, ScriptPilot):
                    if len(locations) != 1:
                        raise SnapshotCorrupt("Expected one script rule location.")
                    observations.append(script_quality(
                        data, identity, pilot.component, before, after, target,
                        locations[0], metrics,
                    ))
                else:
                    observations.append(measure_quality(
                        data, self.quality, original, combined, quality_paths(pilot), target,
                        locations, before, identity, metrics,
                        cpp_component=pilot.component if isinstance(pilot, CppPilot) else None,
                        cpp_runtime=self.worker.runtime if isinstance(pilot, CppPilot) else None,
                    ))
            quality = Quality(
                min((q.outcome for q in observations),
                    key=("WORSE", "UNCHANGED", "NOT_COMPARABLE", "IMPROVED").index),
                None if all(q.outcome == "IMPROVED" for q in observations)
                else "COMBINED_TARGET_NOT_IMPROVED",
                tuple(m for q in observations for m in q.metric_ids),
                max(q.new_findings for q in observations),
            )
        security = measure_security(
            data, metadata, before, after, identity,
            pilot.component.language if isinstance(pilot, ScriptPilot) else None,
        )
        combined_record = ValidationResult(
            **identity, id=f"validation:{uuid4().hex}", kind="ValidationResult",
            candidate_ids=[draft.candidate.id for draft in drafts], validation_scope="COMBINED",
            workspace_kind="FRESH_V0_COMBINATION", workspace_manifest_artifact_id=artifact.id,
            execution_status=regression.execution, build_status=regression.build,
            behavior_status=regression.behavior, behavior_reason=regression.reason,
            quality_outcome=quality.outcome, quality_reason=quality.reason,
            security_status=security.status, security_reason=security.reason,
            security_execution_status=security.execution,
            security_evidence_ids=list(security.evidence_ids),
            security_finding_ids=list(security.finding_ids),
            test_result_ids=list(regression.test_ids), metric_ids=list(quality.metric_ids),
            evidence_ids=list(regression.evidence_ids),
            reason=None if regression.execution == "COMPLETED" else (
                regression.reason or "REGRESSION_VERIFICATION_INCOMPLETE"
            ),
        )
        rejected = tuple(reason for failed, reason in (
            (regression.build == "FAILED", "BUILD_FAILED"),
            (regression.behavior == "FAILED", "COMBINED_REGRESSION"),
            (regression.coverage_reason == "COVERAGE_LOSS", "COVERAGE_LOSS"),
            (quality.reason == "COMBINED_TARGET_NOT_IMPROVED", "COMBINED_TARGET_NOT_IMPROVED"),
            (quality.new_findings > 0, "NEW_QUALITY_FINDINGS"),
            (bool(security.new_finding_ids), "NEW_SECURITY_FINDINGS"),
        ) if failed)
        incomplete = tuple(reason for missing, reason in (
            (regression.build != "PASSED" and regression.build != "FAILED", "BUILD_UNVERIFIED"),
            (regression.behavior == "UNVERIFIED", "BEHAVIOR_UNVERIFIED"),
            (regression.coverage_reason not in {None, "COVERAGE_LOSS"}, "COVERAGE_UNVERIFIED"),
            (quality.outcome == "NOT_COMPARABLE", "STATIC_SCAN_INCOMPLETE"),
            (security.status not in {"CLEAN", "FINDINGS"}, "SECURITY_SCAN_INCOMPLETE"),
        ) if missing)
        evidence = {
            "validation": combined_record.model_dump(mode="json"),
            "regression": regression.facts, "new_quality_findings": quality.new_findings,
            "new_security_finding_ids": list(security.new_finding_ids),
            "records": [item.model_dump(mode="json") for item in data.records],
            "artifacts": [
                item.model_dump(mode="json") for item in {a.id: a for a in data.artifacts}.values()
            ],
            "payloads": {
                item.id: b64encode(payload).decode("ascii")
                for item in data.artifacts
                if (payload := data.payloads.get(item.id)) is not None
                and sha256(payload).hexdigest() == item.sha256
            },
        }
        if rejected or incomplete:
            verdict = "REJECTED" if rejected else "INCOMPLETE"
            return Result(State.UNVERIFIED, verdict, rejected + incomplete, evidence)
        return Result(State.FINALIZED, "VALIDATED", (), evidence, _archive(after))
