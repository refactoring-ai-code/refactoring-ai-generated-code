"""Trusted operator command for source-bound Java pilot findings and baseline evidence."""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from backend.analyzers.security.snapshot import snapshot_scope
from backend.api.issue_selection import PILOT_SUITE_SHA256, IssueSelections
from backend.app.config import Settings
from backend.core.schemas.models import (
    ContractBundle,
    DependencyEdge,
    Evidence,
    Finding,
    LanguageAdapterCapabilities,
    Metric,
    TestSuite,
)
from backend.core.schemas.validation import check, validate_bundle
from backend.core.workflow import Mutation, State, Workflow
from backend.language_adapters.analysis import SnapshotIntegrityError, analyze_version
from backend.storage.database import state_engine
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable, SourceSnapshots
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import FrozenTests, SandboxOutcome, SandboxWorker
from backend.validation.test_adapters.java_pilot import FIXED_TEST, POM, UPLOADED_POM

_SEAL = Path(__file__).resolve().parents[2] / "tests/validation/characterization"


def _pilot_inputs(seal_directory: Path = _SEAL) -> tuple[FrozenTests, bytes]:
    manifest = (seal_directory / "frozen-suite.json").read_bytes()
    characterization = (seal_directory / "InventoryCharacterizationTest.java").read_bytes()
    if sha256(manifest).hexdigest() != PILOT_SUITE_SHA256:
        raise SnapshotCorrupt("The Java pilot suite seal differs from the accepted record.")
    suite = TestSuite(
        id=f"suite:{PILOT_SUITE_SHA256}",
        sha256=PILOT_SUITE_SHA256,
        case_ids=json.loads(manifest)["case_ids"],
    )
    return FrozenTests(suite, manifest), characterization


def _gate_bundle(
    quality: ContractBundle,
    baseline: SandboxOutcome,
    protected: frozenset[str] = frozenset(),
) -> ContractBundle:
    """Expose finding metadata, source identities and closed evidence references."""
    findings = [record for record in quality.records if isinstance(record, Finding)]
    metrics = [
        record for record in quality.records
        if isinstance(record, Metric)
        and (protected or record.name in {"pmd_finding_count", "cpd_duplicate_line_count"})
        and record.phase == "BASELINE"
    ]
    included = {record.id for record in [*findings, *metrics]}
    included.update(
        record.id for record in quality.records
        if isinstance(record, LanguageAdapterCapabilities)
        or isinstance(record, DependencyEdge) or record.kind == "Symbol"
        or isinstance(record, Evidence) and record.tool.tool_id in {"pmd", "cpd"}
    )
    by_id = {record.id: record for record in quality.records}
    pending = list(included)
    while pending:
        record = by_id[pending.pop()]
        references = {
            identifier
            for field in ("evidence_ids", "location_ids", "symbol_ids", "capability_ids")
            for identifier in getattr(record, field, ())
        }
        references.update(
            identifier
            for field in ("location_id", "symbol_id", "from_symbol_id", "to_symbol_id")
            if (identifier := getattr(record, field, None)) is not None
        )
        pending.extend(references - included)
        included.update(references)
    records = [record for record in quality.records if record.id in included]
    if protected and baseline.evidence is not None:
        # Keep Roslyn's identifier coordinates in the analysis evidence. Gate 1
        # needs the enclosing declaration span observed by the same helper.
        spans = {}
        for item in records:
            if item.kind == "SourceLocation" and item.symbol_id and item.resolution == "RESOLVED":
                spans.setdefault((item.symbol_id, item.file_id), []).append(item)

        def callable_span(record):
            if record.kind != "Symbol" or record.language != "CSHARP":
                return record
            anchor = by_id[record.location_id]
            extents = [
                loc for loc in spans.get((record.id, anchor.file_id), ())
                if loc.id != anchor.id and anchor.resolution == "RESOLVED"
                and (loc.start_line, loc.start_column) <= (anchor.start_line, anchor.start_column)
                and (loc.end_line, loc.end_column) >= (anchor.end_line, anchor.end_column)
            ]
            if len(extents) != 1:
                return record
            return record.model_copy(update={"location_id": extents[0].id})

        records = [callable_span(record) for record in records]

        # Static observations alone remain ineligible. Only the sealed product
        # path may offer a supported target, subject to the passing baseline.
        def eligible(record):
            if (not isinstance(record, Finding) or record.eligibility != "INELIGIBLE"
                    or record.classification != "QUALITY_REFACTOR"
                    or len(record.location_ids) != 1
                    or (record.tool.tool_id, record.rule_id) not in {
                        ("eslint", "no-debugger"), ("ruff", "E712"), ("ruff", "F401"),
                    }):
                return record
            location = by_id[record.location_ids[0]]
            if location.resolution != "RESOLVED" or location.path in protected:
                return record
            return record.model_copy(update={"eligibility": "ELIGIBLE", "eligibility_reason": None})

        records = [eligible(record) for record in records]
    artifact_ids = {record.artifact_id for record in records if isinstance(record, Evidence)}
    artifacts = [artifact for artifact in quality.artifacts if artifact.id in artifact_ids]
    baseline_bundle = baseline.evidence
    if baseline_bundle is not None:
        check(baseline_bundle.scope == quality.scope, "SCOPE_MISMATCH", "scope")
        records.extend(r for r in baseline_bundle.records
                       if not protected or r.kind in {"TestResult", "Evidence", "Metric"})
        artifacts.extend(baseline_bundle.artifacts)
    if not records:
        # Keep the adapter's explicit incomplete-capability records if there was no output.
        return quality

    return validate_bundle(
        quality.model_copy(
            update={
                "files": [
                    file.model_copy(
                        update={"frozen": True,
                                "protected_test": file.path == FIXED_TEST or file.path in protected}
                    )
                    if file.path in protected or file.path in {FIXED_TEST, POM, UPLOADED_POM}
                    else file
                    for file in quality.files
                ],
                "artifacts": artifacts,
                "records": records,
                "test_suites": baseline_bundle.test_suites if baseline_bundle else [],
            }
        )
    )


def run_analysis(
    snapshots: SourceSnapshots,
    actor: str,
    version_id: str,
    runtime: DockerSandbox,
    consent_version: str,
    *,
    seal_directory: Path = _SEAL,
    component_seal: bytes | None = None,
) -> tuple[str, State]:
    """Build one analysis from an authenticated owner's V0 and the accepted suite."""
    description = snapshots.describe(actor, version_id)
    with snapshots.engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        _, sources = snapshots.verify_files(db, actor, version_id)
    scope = snapshot_scope(description, sources)
    protected = frozenset()
    if component_seal is None:
        from backend.validation.candidates.profiles import pilot_paths

        pilot_paths(sources)
        frozen, characterization = _pilot_inputs(seal_directory)
        profile = {"java_pilot": True, "characterization": characterization}
    else:
        from backend.validation.candidates.profiles import component_profile

        key, pilot = component_profile(description, sources, component_seal)
        frozen = pilot.frozen
        protected = frozenset(frozen.verify(sources))
        profile = {key + "_component": pilot.component}
    workflow = Workflow(snapshots.engine)
    mutation = Mutation(actor, f"analysis-{uuid4().hex}")
    workflow.create_run(scope, mutation)
    for source, target in (
        (State.UPLOADED, State.BASELINE_CREATED),
        (State.BASELINE_CREATED, State.LANGUAGE_ROUTED),
        (State.LANGUAGE_ROUTED, State.ANALYZING),
    ):
        workflow.transition(scope.run_id, source, target, Mutation(actor, uuid4().hex))

    try:
        quality = analyze_version(snapshots, actor, version_id, scope)
        if quality.bundle is None:
            workflow.transition(
                scope.run_id,
                State.ANALYZING,
                State.UNVERIFIED,
                Mutation(actor, uuid4().hex),
            )
            return scope.analysis_id, State.UNVERIFIED
        baseline = SandboxWorker(snapshots, runtime, consent_version).execute(
            actor_id=actor,
            scope=scope,
            operation="test",
            argv=(),
            frozen=frozen,
            **profile,
        )
        bundle = _gate_bundle(quality.bundle, baseline, protected)
        state = IssueSelections(snapshots).publish(actor, bundle, baseline.receipt, frozen.manifest)
        return scope.analysis_id, state
    except (
        OSError,
        ValueError,
        SnapshotCorrupt,
        SnapshotUnavailable,
        SnapshotIntegrityError,
        SQLAlchemyError,
    ):
        workflow.transition(
            scope.run_id,
            State.ANALYZING,
            State.UNVERIFIED,
            Mutation(actor, uuid4().hex),
        )
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actor_id", help="Actor that owns the uploaded snapshot")
    parser.add_argument("version_id", help="The version: ID returned by authenticated upload")
    parser.add_argument("--sandbox-image", required=True, help="Accepted local Docker image ID")
    parser.add_argument("--consent-version", required=True, help="Current dynamic consent version")
    parser.add_argument("--component-seal", type=Path, help="Trusted non-Java frozen manifest")
    args = parser.parse_args()
    engine = state_engine(Settings.from_environment().database_path)
    try:
        analysis_id, state = run_analysis(
            SourceSnapshots(engine),
            args.actor_id,
            args.version_id,
            DockerSandbox(args.sandbox_image),
            args.consent_version,
            component_seal=args.component_seal.read_bytes() if args.component_seal else None,
        )
    except (
        OSError,
        ValueError,
        SnapshotCorrupt,
        SnapshotUnavailable,
        SnapshotIntegrityError,
        SQLAlchemyError,
    ):
        print("Issue analysis could not be completed.", file=sys.stderr)
        return 2
    finally:
        engine.dispose()
    print(json.dumps({"analysis_id": analysis_id, "state": state}))
    return 0 if state == State.AWAITING_ISSUE_SELECTION else 1


if __name__ == "__main__":
    sys.exit(main())
