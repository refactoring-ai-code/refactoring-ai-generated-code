"""Sealed .NET behavior, coverage and candidate checks through the Linux sandbox."""

import base64
import json
import os
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

import pytest
import rfc8785

from backend.analyzers.security.snapshot import git_tree_id
from backend.core.schemas.models import (
    Artifact,
    Attempt,
    ContractBundle,
    IssueSelection,
    PatchCandidate,
    Scope,
)
from backend.core.schemas.models import TestSuite as FrozenSuite
from backend.core.schemas.validation import (
    PatchPolicy,
    finding_fingerprint,
    selection_fingerprint,
    validate_bundle,
)
from backend.core.workflow import Mutation, Workflow, utc_now
from backend.language_adapters.analysis import analyze_snapshot
from backend.language_adapters.csharp.sandbox import TOOLCHAIN, observe_csharp, plan_csharp
from backend.language_adapters.router import route
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits, redact_source, validate_diff
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SourceSnapshots
from backend.validation.candidates.service import CandidateValidator, CSharpPilot
from backend.validation.sandbox.docker import DockerSandbox, RuntimeResult
from backend.validation.sandbox.service import FrozenTests, SandboxWorker

_ACTOR = "actor:f14-csharp"
_POLICY = "f14-csharp-v1"
_SRC = "app/src/Calculator.cs"
_TEST = "app/tests/CalculatorTests.cs"
_FIXTURE = Path(__file__).with_name("fixtures") / "f14-cs"
_TEMPLATE = Path(__file__).resolve().parents[1] / "contracts/fixtures/core.json"


@pytest.fixture
def fixture(tmp_path):
    engine = state_engine(tmp_path / "csharp.db")
    migrate_state(engine)
    snapshots = SourceSnapshots(engine)

    def create(*, skip=False, lock=True):
        raw = {
            "app/Fixture.csproj": (TOOLCHAIN / "Fixture.csproj").read_bytes(),
            _SRC: (_FIXTURE / "Calculator.cs").read_bytes(),
            _TEST: (_FIXTURE / "CalculatorTests.cs").read_bytes(),
        }
        if skip:
            raw[_TEST] = raw[_TEST].replace(
                b"[Fact]\n    public void Negative",
                b'[Fact(Skip = "skip proof")]\n    public void Negative',
            )
        if lock:
            raw["app/packages.lock.json"] = (TOOLCHAIN / "packages.lock.json").read_bytes()
        intake = Intake()
        for name, content in raw.items():
            intake.add_bytes(intake.register(name), content)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = False
        saved = snapshots.create(
            intake.finish(),
            "folder",
            "csharp",
            decisions,
            Policy(dict.fromkeys(CONSENT_KINDS, _POLICY), 1),
            Mutation(_ACTOR, "source-csharp"),
        )
        scope = Scope(
            project_id=saved["project_id"],
            version_id=saved["version_id"],
            analysis_id="analysis:f14-csharp",
            run_id="run:f14-csharp",
            source_revision=git_tree_id(raw),
            baseline_sha256=saved["manifest_sha256"],
        )
        Workflow(engine).create_run(scope, Mutation(_ACTOR, "run-csharp"))
        metadata = snapshots.describe(_ACTOR, scope.version_id)
        (component,) = route(metadata["manifest"]).components
        case_ids = [
            "case:" + sha256(("Genesis.Fixture.CalculatorTests." + name).encode()).hexdigest()
            for name in ("Negative", "Nonnegative")
        ]
        manifest = rfc8785.dumps(
            {
                "files": [{"path": _TEST, "sha256": sha256(raw[_TEST]).hexdigest()}],
                "case_ids": case_ids,
            }
        )
        digest = sha256(manifest).hexdigest()
        suite = FrozenSuite(id=f"suite:{digest}", sha256=digest, case_ids=case_ids)
        frozen = FrozenTests(suite, manifest)
        return snapshots, scope, component, frozen, raw, metadata["manifest"]

    try:
        yield create
    finally:
        engine.dispose()


def _worker(fixture, *, real):
    image = os.getenv("GENESIS_TEST_SANDBOX_IMAGE_ID") if real else None
    if real:
        assert image, "approved .NET sandbox image required"
    return SandboxWorker(fixture[0], DockerSandbox(image), _POLICY)


def _run(fixture, operation, *, real=True):
    _, scope, component, frozen, *_ = fixture
    return _worker(fixture, real=real).execute(
        actor_id=_ACTOR,
        scope=scope,
        operation=operation,
        argv=(),
        frozen=frozen,
        csharp_component=component,
    )


def test_real_dotnet_build_test_coverage(fixture):
    case = fixture()
    build = _run(case, "build")
    tested = _run(case, "test")
    assert build.csharp and build.csharp.facts["build"]["status"] == "PASSED", json.loads(
        build.receipt
    )
    assert tested.csharp, json.loads(tested.receipt)
    assert tested.csharp.facts["test"] == {
        "outcome": "PASSED",
        "total": 2,
        "passed": 2,
        "failed": 0,
        "skipped": 0,
    }, tested.csharp.facts
    coverage = tested.csharp.facts["coverage"]
    assert coverage["percent"] == 100 and coverage["covered"] > 0, tested.csharp.facts
    assert coverage["paths"] == [_SRC]
    assert tested.csharp.facts["environment_sha256"] == build.csharp.facts["environment_sha256"]
    caps = {
        record.capability: record
        for record in tested.evidence.records
        if record.kind == "Capability"
    }
    assert caps["test"].tool.tool_id == "xunit"
    assert caps["coverage"].tool.tool_id == "coverlet.collector"
    assert caps["safe_patch"].status == "UNAVAILABLE"


def test_real_skipped_dotnet_test_cannot_pass(fixture):
    result = _run(fixture(skip=True), "test")
    assert result.csharp, json.loads(result.receipt)
    assert result.csharp.facts["test"]["skipped"] == 1, result.csharp.facts
    assert result.csharp.facts["test"]["outcome"] == "UNVERIFIED"
    assert result.csharp.facts["coverage"]["percent"] is None


def test_missing_lock_or_approved_runtime(fixture):
    no_lock = _run(fixture(lock=False), "test", real=False)
    assert no_lock.result.reason == "NUGET_LOCK_MISSING"
    assert no_lock.csharp is None


def test_runtime_absence_never_measures_zero(fixture):
    no_runtime = _run(fixture(), "test", real=False)
    assert no_runtime.result.reason == "SANDBOX_UNAVAILABLE"
    assert no_runtime.csharp.facts["coverage"]["percent"] is None
    assert no_runtime.csharp.facts["test"]["outcome"] == "UNVERIFIED"


def test_malformed_coverage_cannot_become_a_measured_zero(fixture):
    _, _, component, frozen, raw, _ = fixture()
    plan = plan_csharp(component, raw, frozen.verify(raw))
    trx = b"""<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">
      <TestDefinitions>
        <UnitTest id="1"><TestMethod className="Genesis.Fixture.CalculatorTests"
          name="Negative" /></UnitTest>
        <UnitTest id="2"><TestMethod className="Genesis.Fixture.CalculatorTests"
          name="Nonnegative" /></UnitTest>
      </TestDefinitions>
      <Results>
        <UnitTestResult testId="1" outcome="Passed" />
        <UnitTestResult testId="2" outcome="Passed" />
      </Results>
      <ResultSummary><Counters total="2" passed="2" failed="0" /></ResultSummary>
    </TestRun>"""
    broken = b'<coverage lines-covered="0" lines-valid="0" />'
    runtime = RuntimeResult(
        "COMPLETED",
        "COMMAND_EXITED_ZERO",
        environment_sha256="c" * 64,
        container_exit_code=0,
        report_status="COLLECTED",
        csharp_report=json.dumps(
            {
                "operation": "test",
                "status": "TEST_REPORTED",
                "sdk": "10.0.405",
                "build": "PASSED",
                "test_exit": 0,
                "trx": base64.b64encode(trx).decode(),
                "coverage": base64.b64encode(broken).decode(),
            }
        ).encode(),
    )
    facts = observe_csharp(runtime, plan, frozen.suite, "test")
    assert facts["test"]["outcome"] == "PASSED"
    assert facts["reason"] == "DOTNET_COVERAGE_UNVERIFIED"
    assert facts["coverage"]["percent"] is None


def _candidate(fixture, baseline, replacement):
    snapshots, scope, _, frozen, raw, manifest = fixture
    original = raw[_SRC]
    with snapshots.workspace(_ACTOR, scope.version_id, "candidate") as work:
        analysis = analyze_snapshot(work.path, manifest, scope.baseline_sha256, scope).bundle
    (target,) = (
        record
        for record in analysis.records
        if record.kind == "Finding" and record.rule_id == "CS0219"
    )
    baseline_records = [
        record for record in baseline.evidence.records if record.kind in {"Evidence", "TestResult"}
    ]
    (baseline_test,) = (record for record in baseline_records if record.kind == "TestResult")
    snapshot = {"finding_id": target.id, "fingerprint": finding_fingerprint(target)}
    base = {
        "schema_version": "1.0.0",
        "scope": scope,
        "subject_sha256": scope.baseline_sha256,
        "recorded_at": utc_now(),
    }
    selection = IssueSelection(
        **base,
        kind="IssueSelection",
        id="selection:f14-csharp",
        selected_finding_ids=[target.id],
        snapshots=[snapshot],
        baseline_test_result_ids=[baseline_test.id],
        eligibility="ELIGIBLE",
        reasons=[],
        fingerprint=selection_fingerprint(scope, [snapshot]),
        actor_id=_ACTOR,
        created_at=base["recorded_at"],
        approval_ref="approval:f14-csharp-test",
    )
    bundle = analysis.model_copy(
        update={
            "records": [*analysis.records, *baseline_records, selection],
            "artifacts": [*analysis.artifacts, *baseline.evidence.artifacts],
            "test_suites": [frozen.suite],
        }
    )
    expected = original.replace(b"        int unused = 1;\n", b"")
    if replacement:
        expected = expected.replace(b"? 0 :", b"? -1 :")
    change = "".join(
        unified_diff(
            original.decode().splitlines(True),
            expected.decode().splitlines(True),
            "a/input.cs",
            "b/input.cs",
        )
    )
    source = next(item for item in analysis.files if item.path == _SRC)
    diff, changes = validate_diff(
        change, {"input.cs": redact_source(source, original, frozenset())}, Limits()
    )
    artifact = Artifact(
        id="artifact:csharp-diff",
        sha256=sha256(diff).hexdigest(),
        media_type="text/x-diff",
        redaction="MASKED",
    )
    attempt = Attempt(
        id="attempt:f14-csharp",
        job_id="job:f14-csharp",
        number=1,
        started=True,
        execution_status="COMPLETED",
        reason=None,
        failure_kind=None,
        evidence_ids=[],
        artifact_ids=[artifact.id],
    )
    template = ContractBundle.model_validate_json(_TEMPLATE.read_bytes())
    example = next(record for record in template.records if record.kind == "PatchCandidate")
    candidate = PatchCandidate.model_validate(
        {
            **example.model_dump(mode="python"),
            **base,
            "id": "patch:f14-csharp",
            "job_id": attempt.job_id,
            "attempt_id": attempt.id,
            "selection_id": selection.id,
            "target_finding_id": target.id,
            "diff_artifact_id": artifact.id,
            "diff_sha256": artifact.sha256,
            "allowed_paths": [_SRC],
            "changed_files": changes,
            "output_snapshot_sha256": None,
            "output_manifest_artifact_id": None,
            "output_snapshot_reason": "Pending validation.",
            "validation_ids": [],
            "security_status": "NOT_RUN",
            "security_finding_ids": [],
            "behavior_status": "UNVERIFIED",
            "quality_outcome": "NOT_COMPARABLE",
            "applicability": "UNVERIFIED",
            "rejection_reasons": ["Pending validation."],
        }
    )
    policy = PatchPolicy(scope, (_SRC,), tuple(analysis.files), (frozen.suite,))
    draft = PatchDraft(candidate, attempt, artifact, diff, "Remove unused local.", 1, 1, "1" * 64)
    return bundle, policy, draft


@pytest.mark.parametrize("regression", [False, True], ids=["pass", "regression"])
def test_real_csharp_candidate(fixture, regression):
    case = fixture()
    snapshots, scope, component, frozen, raw, _ = case
    before = snapshots.download(_ACTOR, scope.version_id)
    baseline = _run(case, "test")
    assert baseline.csharp and baseline.csharp.facts["test"]["outcome"] == "PASSED"
    bundle, policy, draft = _candidate(case, baseline, regression)
    result = CandidateValidator(_worker(case, real=True)).validate(
        actor_id=_ACTOR,
        baseline=bundle,
        draft=draft,
        policy=policy,
        quality_paths=(_SRC,),
        csharp=CSharpPilot(component, frozen),
    )
    assert snapshots.download(_ACTOR, scope.version_id) == before
    assert frozen.verify(raw)[_TEST] == sha256(raw[_TEST]).hexdigest()
    assert result.validation is not None, result.reasons
    assert result.validation.build_status == "PASSED", result.facts
    assert result.validation.quality_outcome == "IMPROVED", result.facts
    assert result.validation.behavior_status == ("FAILED" if regression else "PASSED"), result.facts
    assert result.validation.security_status in {"CLEAN", "FINDINGS"}, result.facts
    evidence = [json.loads(raw) for raw in result.artifact_payloads.values()]
    (security,) = (
        item
        for item in evidence
        if isinstance(item, dict) and "comparable" in item and "new_finding_ids" in item
    )
    scanned = {item["tool"]: item["included"] for item in security["baseline"]}
    assert security["comparable"]
    assert _SRC in scanned["semgrep"]
    assert "app/packages.lock.json" in scanned["osv-scanner"]
    assert result.applicability == ("REJECTED" if regression else "APPLICABLE"), result.reasons
    if regression:
        assert "REGRESSION" in result.reasons
        assert result.facts["candidate_tests"]["test"]["failed"] == 1
    assert validate_bundle(result.bundle, patch_policy=policy)
