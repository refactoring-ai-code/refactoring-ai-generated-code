"""Run the F09 gate adapter against the persisted F08 approval and sealed CIR inputs."""

from functools import partial
from hashlib import sha256
from itertools import pairwise

import pytest
from conftest import ROOT

from backend.analyzers.security.snapshot import snapshot_scope
from backend.api.issue_analysis import _pilot_inputs
from backend.api.issue_selection import IssueSelections
from backend.core.schemas.models import (
    Artifact,
    Confidence,
    Evidence,
    Finding,
    IssueSelection,
    SourceLocation,
)
from backend.core.schemas.models import (
    TestResult as CirTestResult,
)
from backend.core.schemas.validation import (
    ContractViolation,
    canonical_sha256,
    finding_fingerprint,
    selection_fingerprint,
)
from backend.core.workflow import Mutation, State, Workflow, utc_now
from backend.language_adapters.analysis import analyze_snapshot
from backend.refactoring.context import build_gate1_context
from backend.refactoring.context.gate1 import load_approval
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake, SourceFile
from backend.storage.source_snapshots import (
    CONSENT_KINDS,
    Policy,
    SnapshotCorrupt,
    SnapshotUnavailable,
    SourceSnapshots,
)
from backend.storage.state_schema import analysis_results, approvals, issue_selections
from backend.validation.sandbox.docker import RuntimeResult
from backend.validation.sandbox.service import _outcome
from backend.validation.test_adapters.java_pilot import FIXED_TEST

ACTOR = "actor:context-owner"
SOURCE = b"class Example {\n  int compute(int x) { return x; }\n}\n"
SOURCE_PATH = "Example.java"


@pytest.fixture
def make_approved_store(tmp_path, helper_jar, monkeypatch):
    return partial(_approved_store, tmp_path, helper_jar, monkeypatch)


@pytest.fixture
def approved_store(make_approved_store):
    return make_approved_store({SOURCE_PATH: SOURCE}, {"gate": SOURCE_PATH})


def test_boolean_exit_code_cannot_open_gate_one(make_approved_store):
    state = make_approved_store({SOURCE_PATH: SOURCE}, {"gate": SOURCE_PATH}, exit_code=False)
    assert state == State.UNVERIFIED


def _approved_store(tmp_path, helper_jar, monkeypatch, sources, targets, *, combined=False,
                    target_lines=None, exit_code=0):
    engine = state_engine(tmp_path / "ctx.sqlite")
    migrate_state(engine)
    store = SourceSnapshots(engine)
    sources = {**sources, FIXED_TEST: (ROOT / FIXED_TEST).read_bytes()}
    intake = Intake()
    intake.files.extend(SourceFile(path, data) for path, data in sources.items())
    description = store.create(
        intake,
        "folder",
        "java",
        dict.fromkeys(CONSENT_KINDS, True),
        Policy(dict.fromkeys(CONSENT_KINDS, "test-v1"), 1),
        Mutation(ACTOR, "test-upload"),
    )
    scope = snapshot_scope(description, sources)
    workflow = Workflow(engine)
    workflow.create_run(scope, Mutation(ACTOR, "test-analysis"))
    states = (State.UPLOADED, State.BASELINE_CREATED, State.LANGUAGE_ROUTED, State.ANALYZING)
    for before, after in pairwise(states):
        workflow.transition(scope.run_id, before, after, Mutation(ACTOR, f"test-{after}"))
    monkeypatch.setenv("GENESIS_JAVA_HELPER_JAR", str(helper_jar))
    with store.workspace(ACTOR, scope.version_id, "candidate") as copy:
        analysis = analyze_snapshot(copy.path, description["manifest"], copy.baseline_sha256, scope)
    java = analysis.bundle
    assert java is not None
    files = [
        file.model_copy(update={"frozen": True, "protected_test": True})
        if file.path == FIXED_TEST else file
        for file in java.files
    ]
    by_path = {file.path: file for file in files}
    seal, _ = _pilot_inputs(ROOT / "tests/validation/characterization")
    base = {
        "schema_version": "1.0.0",
        "scope": scope,
        "subject_sha256": scope.baseline_sha256,
        "recorded_at": utc_now(),
    }
    # Seal-shaped deterministic receipt for evaluating the storage and CIR contracts.
    # The real worker and frozen suite runs belong to F08's Linux Docker tests.
    result = RuntimeResult(
        "COMPLETED",
        "CONTRACT_FIXTURE",
        engine_version="fixture",
        environment_sha256="a" * 64,
        container_exit_code=exit_code,
    )
    receipt = _outcome(
        scope,
        "test",
        result,
        manifest=scope.baseline_sha256,
        source=canonical_sha256(
            [{"path": path, "sha256": sha256(data).hexdigest()}
             for path, data in sorted(sources.items())]
        ),
        frozen=seal.suite.sha256,
        behavior_status="PASSED",
    )
    (receipt_evidence,) = receipt.evidence.records
    test = CirTestResult(
        **base,
        kind="TestResult",
        id="test:approved-frozen",
        suite_id=seal.suite.id,
        suite_sha256=seal.suite.sha256,
        tool=receipt_evidence.tool,
        environment_sha256=result.environment_sha256,
        execution_status="COMPLETED",
        outcome="PASSED",
        total=len(seal.suite.case_ids),
        passed=len(seal.suite.case_ids),
        failed=0,
        skipped=0,
        reason=None,
        evidence_ids=[receipt_evidence.id],
    )
    locations = {
        target: SourceLocation(
            **base,
            kind="SourceLocation",
            id=f"location:{target}-finding",
            path=path,
            file_id=by_path[path].id,
            file_sha256=by_path[path].sha256,
            resolution="RESOLVED",
            reason=None,
            start_line=(target_lines or {}).get(target, 2),
            start_column=24,
            end_line=(target_lines or {}).get(target, 2),
            end_column=32,
            symbol_id=None,
        )
        for target, path in targets.items()
    }
    artifact = Artifact(
        id="artifact:gate-fixture",
        sha256=sha256(b"synthetic quality evidence").hexdigest(),
        media_type="application/json",
        redaction="NO_SENSITIVE_CONTENT",
    )
    proofs = {
        target: Evidence(
            **base,
            kind="Evidence",
            id=f"evidence:{target}",
            producer_kind="DETERMINISTIC_TOOL",
            actor_id=None,
            tool=receipt_evidence.tool,
            rule_id="fixture/target",
            model=None,
            artifact_id=artifact.id,
            location_ids=[location.id],
            symbol_ids=[],
            verification="VERIFIED",
            confidence=Confidence(value=1.0, reason=None),
            redaction=artifact.redaction,
        )
        for target, location in locations.items()
    }
    findings = [
        Finding(
            **base,
            kind="Finding",
            id=f"finding:{target}",
            classification="QUALITY_REFACTOR",
            category="QUALITY",
            rule_id="fixture/target",
            tool=proofs[target].tool,
            location_ids=[location.id],
            evidence_ids=[proofs[target].id],
            confidence=proofs[target].confidence,
            eligibility="ELIGIBLE",
            eligibility_reason=None,
            status="OPEN",
        )
        for target, location in locations.items()
    ]
    if combined:
        findings = [findings[0].model_copy(update={
            "location_ids": [loc.id for loc in locations.values()],
            "evidence_ids": [proof.id for proof in proofs.values()],
        })]
    bundle = java.model_copy(update={
        "files": files,
        "artifacts": [artifact, *receipt.evidence.artifacts],
        "records": [*locations.values(), *proofs.values(), *findings, receipt_evidence, test],
        "test_suites": [seal.suite],
    })
    selections = IssueSelections(store)
    state = selections.publish(ACTOR, bundle, receipt.receipt, seal.manifest)
    if exit_code is False:
        return state
    assert state == State.AWAITING_ISSUE_SELECTION
    fingerprints = [
        {"finding_id": finding.id, "fingerprint": finding_fingerprint(finding)}
        for finding in findings
    ]
    proposal = IssueSelection(
        **base,
        kind="IssueSelection",
        id="selection:proposal",
        selected_finding_ids=[finding.id for finding in findings],
        baseline_test_result_ids=[test.id],
        snapshots=fingerprints,
        fingerprint=selection_fingerprint(scope, fingerprints),
        actor_id=ACTOR,
        created_at=base["recorded_at"],
        approval_ref="approval:proposal",
        eligibility="ELIGIBLE",
        reasons=[],
    )
    selected = selections.select(scope.analysis_id, proposal, Mutation(ACTOR, "test-gate"))
    return store, selected.records[-1]


def test_build_uses_saved_gate_approval_and_real_java_symbols(approved_store):
    store, selection = approved_store
    result = build_gate1_context(
        store,
        actor_id=ACTOR,
        analysis_id=selection.scope.analysis_id,
        selection_id=selection.id,
        finding_id=selection.selected_finding_ids[0],
        max_tokens=100,
        measure_tokens=lambda _: 90,
    )
    catalog = {record.id: record for record in result.catalog.records}
    assert catalog[result.package.target_symbol_id].signature == "Example.compute(int)"
    assert catalog[selection.id] == selection
    assert result.package.scope == selection.scope
    assert result.package.test_result_ids == selection.baseline_test_result_ids
    assert result.package.completeness == "INCOMPLETE"
    assert result.masked_payload is None


def test_gate_rejects_foreign_actor_and_stale_selection(approved_store):
    store, selection = approved_store
    with pytest.raises(SnapshotUnavailable):
        load_approval(
            store,
            actor_id="actor:other",
            analysis_id=selection.scope.analysis_id,
            selection_id=selection.id,
        )
    with pytest.raises(ContractViolation) as error:
        load_approval(
            store,
            actor_id=ACTOR,
            analysis_id=selection.scope.analysis_id,
            selection_id="selection:stale",
        )
    assert error.value.code == "STALE_SELECTION"


@pytest.mark.parametrize(
    ("table", "values", "message"),
    [
        (issue_selections, {"snapshot": b"private-invalid-selection"}, "selection is malformed"),
        (
            analysis_results,
            {"baseline_receipt": b"private-invalid-receipt"},
            "evidence is malformed",
        ),
        (approvals, {"fingerprint": "b" * 64}, "(?i)selection"),
    ],
)
def test_gate_rejects_corrupt_persisted_evidence(approved_store, table, values, message):
    store, selection = approved_store
    with store.engine.begin() as db:
        db.execute(table.update().where(table.c.run_id == selection.scope.run_id).values(**values))
    with pytest.raises((ContractViolation, SnapshotCorrupt), match=message) as error:
        load_approval(
            store,
            actor_id=ACTOR,
            analysis_id=selection.scope.analysis_id,
            selection_id=selection.id,
        )
    assert "private-invalid-" not in str(error.value)
