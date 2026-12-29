"""Persistence and server-side policy for the first product approval gate."""

import json
from hashlib import sha256
from uuid import uuid4

import rfc8785
from sqlalchemy import Connection, select

from backend.analyzers.security.snapshot import git_tree_id
from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import (
    ContractBundle,
    Evidence,
    Finding,
    FindingSnapshot,
    IssueSelection,
    Scope,
    SourceLocation,
    TestResult,
)
from backend.core.schemas.validation import (
    PatchPolicy,
    canonical_sha256,
    check,
    finding_fingerprint,
    selection_fingerprint,
    validate_bundle,
)
from backend.core.workflow import (
    Gate,
    Mutation,
    State,
    _apply_transition,
    record_gate_approval,
    utc_now,
)
from backend.storage.database import state_write
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable, SourceSnapshots
from backend.storage.state_schema import analysis_results, issue_selections, runs, versions

PILOT_SUITE_SHA256 = "525ec7bf9deb64e9e867df6d845ca2d39d68fffb71282c37670f2d30e7343e4d"
CHARACTERIZATION_PATH = (
    "tests/fixtures/java-inventory-v0/src/test/java/org/genesis/pilot/"
    "InventoryCharacterizationTest.java"
)


def _policy(bundle: ContractBundle) -> PatchPolicy:
    return PatchPolicy(bundle.scope, (), tuple(bundle.files), tuple(bundle.test_suites))


def _v0(
    snapshots: SourceSnapshots,
    db: Connection,
    actor: str,
    scope: Scope,
) -> dict[str, bytes]:
    digest, sources = snapshots.verify_files(db, actor, scope.version_id)
    if digest != scope.baseline_sha256 or git_tree_id(sources) != scope.source_revision:
        raise SnapshotCorrupt("Analysis does not match immutable source.")
    return sources


def _passing_baseline(
    bundle: ContractBundle,
    raw_receipt: bytes | None,
    manifest: bytes | None,
    sources: dict[str, bytes],
) -> list[str]:
    if raw_receipt is None or manifest is None:
        return []
    receipt = json.loads(raw_receipt)
    scope = bundle.scope
    digest = sha256(manifest).hexdigest()
    if (
        receipt["run_id"] != scope.run_id
        or receipt["analysis_id"] != scope.analysis_id
        or receipt["version_id"] != scope.version_id
        or receipt["source_revision"] != scope.source_revision
        or receipt["manifest_sha256"] != scope.baseline_sha256
        or receipt["source_sha256"]
        != canonical_sha256(
            [
                {"path": path, "sha256": sha256(data).hexdigest()}
                for path, data in sorted(sources.items())
            ]
        )
        or receipt["operation"] != "test"
        or receipt["frozen_suite_sha256"] != digest
        or not receipt["environment_sha256"]
        or receipt["execution_status"] != "COMPLETED"
        or type(receipt.get("container_exit_code")) is not int
        or receipt["container_exit_code"] != 0
        or receipt["behavior_status"] != "PASSED"
    ):
        return []

    pilot = digest == PILOT_SUITE_SHA256
    if not pilot and any(f.path.endswith(".java") for f in bundle.files):
        return []
    seal = json.loads(manifest)
    if not seal.get("files") or not seal.get("case_ids"):
        return []
    stored_files = {entry.path: entry for entry in bundle.files}
    for entry in seal["files"]:
        if pilot and entry["path"] == CHARACTERIZATION_PATH:
            # The isolated worker adds and verifies this test on a derivative of V0.
            continue
        file = stored_files.get(entry["path"])
        if file is None or file.sha256 != entry["sha256"] or not file.protected_test:
            return []

    records = {record.id: record for record in bundle.records}
    artifacts = {artifact.id: artifact for artifact in bundle.artifacts}
    receipt_digest = sha256(raw_receipt).hexdigest()
    proof = records.get(f"evidence:{receipt_digest}")
    if not (
        isinstance(proof, Evidence)
        and proof.verification == "VERIFIED"
        and proof.tool.tool_id == "docker-isolated-worker"
        and proof.subject_sha256 == scope.baseline_sha256
        and proof.tool.config_sha256 == receipt["environment_sha256"]
        and artifacts[proof.artifact_id].sha256 == receipt_digest
    ):
        return []

    suites = {
        suite.id
        for suite in bundle.test_suites
        if suite.sha256 == digest and suite.case_ids == seal["case_ids"]
    }
    return sorted(
        record.id
        for record in bundle.records
        if isinstance(record, TestResult)
        and (pilot or record.tool.tool_id in {"pytest", "vitest", "ctest", "go-test", "xunit"})
        and record.suite_id in suites
        and record.suite_sha256 == digest
        and record.subject_sha256 == scope.baseline_sha256
        and record.environment_sha256 == receipt["environment_sha256"]
        and record.execution_status == "COMPLETED"
        and record.outcome == "PASSED"
        and record.total
        and record.passed == record.total
        and record.failed == record.skipped == 0
    )


def _finding_snapshots(
    bundle: ContractBundle,
    sources: dict[str, bytes],
    selected: list[str],
) -> list[FindingSnapshot]:
    records = {record.id: record for record in bundle.records}
    files = {file.id: file for file in bundle.files}
    snapshots = []
    for finding_id in selected:
        finding = records.get(finding_id)
        check(isinstance(finding, Finding), "STALE_SELECTION", "selected_finding_ids")
        check(
            finding.classification == "QUALITY_REFACTOR"
            and finding.category not in ("SECURITY", "BASELINE")
            and finding.status == "OPEN"
            and finding.eligibility == "ELIGIBLE"
            and finding.subject_sha256 == bundle.scope.baseline_sha256,
            "VALIDATION_FAILED",
            "selected_finding_ids",
        )
        if finding.category == "DUPLICATION":
            check(len(finding.location_ids) >= 2, "VALIDATION_FAILED", "location_ids")
        for location_id in finding.location_ids:
            location = records[location_id]
            file = files.get(location.file_id) if isinstance(location, SourceLocation) else None
            check(
                file is not None
                and not (file.is_symlink or file.frozen or file.protected_test)
                and file.path in sources,
                "FORBIDDEN_SCOPE",
                "location_ids",
            )
            source_offsets(location, sources[file.path])
        snapshots.append(
            FindingSnapshot(
                finding_id=finding_id,
                fingerprint=finding_fingerprint(finding),
            )
        )
    return snapshots


class IssueSelections:
    def __init__(self, snapshots: SourceSnapshots):
        self.snapshots = snapshots

    def publish(
        self,
        actor: str,
        bundle: ContractBundle,
        receipt: bytes,
        manifest: bytes,
    ) -> State:
        """Commit the trusted worker's result and expose only a verified approval state."""
        bundle = validate_bundle(bundle)
        scope = bundle.scope
        check(bundle.mode == "INTERCHANGE", "INVALID_CONTRACT", "mode")
        with state_write(self.snapshots.engine) as db:
            sources = _v0(self.snapshots, db, actor, scope)
            run = db.execute(
                select(runs.c.state).where(
                    runs.c.id == scope.run_id,
                    runs.c.analysis_id == scope.analysis_id,
                    runs.c.v0_id == scope.version_id,
                    runs.c.actor_id == actor,
                    runs.c.source_revision == scope.source_revision,
                ),
            ).scalar_one_or_none()
            check(run == State.ANALYZING, "VALIDATION_FAILED", "run_id")
            raw = rfc8785.dumps(bundle.model_dump(mode="json"))
            passing = _passing_baseline(bundle, receipt, manifest, sources)
            db.execute(
                analysis_results.insert().values(
                    run_id=scope.run_id,
                    bundle=raw,
                    bundle_sha256=sha256(raw).hexdigest(),
                    baseline_receipt=receipt,
                    frozen_manifest=manifest,
                )
            )
            now = utc_now()
            if passing:
                _apply_transition(
                    db,
                    scope.run_id,
                    State.ANALYZING,
                    State.FINDINGS_READY,
                    actor,
                    now,
                )
                _apply_transition(
                    db,
                    scope.run_id,
                    State.FINDINGS_READY,
                    State.AWAITING_ISSUE_SELECTION,
                    actor,
                    now,
                )
                return State.AWAITING_ISSUE_SELECTION
            target = (
                State.BASELINE_FAILURE
                if json.loads(receipt)["behavior_status"] == "FAILED"
                else State.UNVERIFIED
            )
            _apply_transition(db, scope.run_id, State.ANALYZING, target, actor, now)
            return target

    def _load(self, db: Connection, actor: str, analysis_id: str):
        row = (
            db.execute(
                select(
                    analysis_results,
                    runs.c.state,
                    runs.c.source_revision,
                    runs.c.v0_id,
                    versions.c.project_id,
                    versions.c.manifest_sha256,
                )
                .join(runs, runs.c.id == analysis_results.c.run_id)
                .join(versions, versions.c.id == runs.c.v0_id)
                .where(
                    runs.c.analysis_id == analysis_id,
                    runs.c.actor_id == actor,
                    versions.c.actor_id == actor,
                    versions.c.v0_id == versions.c.id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise SnapshotUnavailable()
        if sha256(row["bundle"]).hexdigest() != row["bundle_sha256"]:
            raise SnapshotCorrupt("Stored analysis differs from its digest.")
        bundle = validate_bundle(row["bundle"])
        scope = Scope(
            project_id=row["project_id"],
            version_id=row["v0_id"],
            analysis_id=analysis_id,
            run_id=row["run_id"],
            source_revision=row["source_revision"],
            baseline_sha256=row["manifest_sha256"],
        )
        if scope != bundle.scope or bundle.mode != "INTERCHANGE":
            raise SnapshotCorrupt("Stored analysis has inconsistent identity.")
        sources = _v0(self.snapshots, db, actor, scope)
        return row, bundle, sources

    def findings(self, actor: str, analysis_id: str) -> tuple[ContractBundle, list[str]]:
        with self.snapshots.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            row, bundle, sources = self._load(db, actor, analysis_id)
            passing = (
                _passing_baseline(
                    bundle,
                    row["baseline_receipt"],
                    row["frozen_manifest"],
                    sources,
                )
                if row["state"] in {State.AWAITING_ISSUE_SELECTION, State.REFACTORING}
                else []
            )
            selection = db.scalar(
                select(issue_selections.c.snapshot).where(
                    issue_selections.c.run_id == row["run_id"],
                ),
            )
            if selection is not None:
                bundle = self._with_selection(bundle, selection)
            return bundle, passing

    def source(self, actor: str, analysis_id: str, file_id: str) -> bytes:
        with self.snapshots.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            _, bundle, sources = self._load(db, actor, analysis_id)
            locations = {
                location
                for finding in bundle.records
                if isinstance(finding, Finding) and finding.classification == "QUALITY_REFACTOR"
                for location in finding.location_ids
            }
            file = next((entry for entry in bundle.files if entry.id == file_id), None)
            if file is None or not any(
                isinstance(record, SourceLocation)
                and record.id in locations
                and record.file_id == file_id
                and record.resolution == "RESOLVED"
                for record in bundle.records
            ):
                raise SnapshotUnavailable()
            return sources[file.path]

    @staticmethod
    def _with_selection(bundle: ContractBundle, raw: bytes) -> ContractBundle:
        snapshot = IssueSelection.model_validate_json(raw)
        return validate_bundle(
            bundle.model_copy(update={"records": [*bundle.records, snapshot]}),
            patch_policy=_policy(bundle),
        )

    def select(
        self,
        analysis_id: str,
        proposal: IssueSelection,
        mutation: Mutation,
    ) -> ContractBundle:
        with state_write(self.snapshots.engine) as db:
            row, bundle, sources = self._load(db, mutation.actor_id, analysis_id)
            check(
                proposal.scope == bundle.scope
                and proposal.subject_sha256 == bundle.scope.baseline_sha256,
                "SCOPE_MISMATCH",
                "scope",
            )
            check(proposal.actor_id == mutation.actor_id, "FORBIDDEN_SCOPE", "actor_id")
            desired_ids = sorted(set(proposal.selected_finding_ids))
            check(
                len(desired_ids) == len(proposal.selected_finding_ids),
                "INVALID_CONTRACT",
                "selected_finding_ids",
            )
            claimed_snapshots = sorted(proposal.snapshots, key=lambda item: item.finding_id)
            body = proposal.model_dump(mode="json")
            body["selected_finding_ids"] = desired_ids
            body["baseline_test_result_ids"] = sorted(proposal.baseline_test_result_ids)
            body["snapshots"] = [item.model_dump(mode="json") for item in claimed_snapshots]
            request_hash = canonical_sha256(body)
            key_hash = sha256(mutation.idempotency_key.encode("ascii")).hexdigest()

            existing = (
                db.execute(
                    select(issue_selections).where(issue_selections.c.run_id == row["run_id"]),
                )
                .mappings()
                .one_or_none()
            )
            if existing is not None:
                check(
                    existing["key_sha256"] == key_hash
                    and existing["request_sha256"] == request_hash,
                    "STALE_SELECTION",
                    "selected_finding_ids",
                )
                return self._with_selection(bundle, existing["snapshot"])

            check(row["state"] == State.AWAITING_ISSUE_SELECTION, "VALIDATION_FAILED", "run_id")
            passing = _passing_baseline(
                bundle,
                row["baseline_receipt"],
                row["frozen_manifest"],
                sources,
            )
            check(
                passing and passing == body["baseline_test_result_ids"],
                "VALIDATION_FAILED",
                "baseline_test_result_ids",
            )
            trusted_snapshots = _finding_snapshots(bundle, sources, desired_ids)
            fingerprint = selection_fingerprint(bundle.scope, trusted_snapshots)
            check(
                claimed_snapshots == trusted_snapshots and proposal.fingerprint == fingerprint,
                "STALE_SELECTION",
                "snapshots",
            )
            now = utc_now()
            snapshot = IssueSelection(
                schema_version="1.0.0",
                kind="IssueSelection",
                id=f"selection:{uuid4().hex}",
                scope=bundle.scope,
                subject_sha256=bundle.scope.baseline_sha256,
                recorded_at=now,
                selected_finding_ids=desired_ids,
                baseline_test_result_ids=passing,
                snapshots=trusted_snapshots,
                fingerprint=fingerprint,
                actor_id=mutation.actor_id,
                created_at=now,
                approval_ref=f"approval:{uuid4().hex}",
                eligibility="ELIGIBLE",
                reasons=[],
            )
            raw = rfc8785.dumps(snapshot.model_dump(mode="json"))
            result = self._with_selection(bundle, raw)
            record_gate_approval(
                db,
                row["run_id"],
                Gate.ISSUE_SELECTION,
                snapshot.approval_ref,
                fingerprint,
                mutation,
            )
            db.execute(
                issue_selections.insert().values(
                    run_id=row["run_id"],
                    approval_id=snapshot.approval_ref,
                    key_sha256=key_hash,
                    request_sha256=request_hash,
                    snapshot=raw,
                )
            )
            return result
