"""Sealed .Go behavior, coverage and candidate checks through the Linux sandbox."""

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
from backend.language_adapters.go.sandbox import PROFILE_DIR
from backend.language_adapters.router import route
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits, redact_source, validate_diff
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SourceSnapshots
from backend.validation.candidates.service import CandidateValidator, GoPilot
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import FrozenTests, SandboxWorker

_ACTOR = "actor:f14-go"
_POLICY = "f14-go-v1"
_SRC = "app/normalize.go"
_TEST = "app/normalize_test.go"
_FIXTURE = Path(__file__).with_name("fixtures") / "f14-go"
_TEMPLATE = Path(__file__).resolve().parents[1] / "contracts/fixtures/core.json"


@pytest.fixture
def fixture(tmp_path):
    engine = state_engine(tmp_path / "go.db")
    migrate_state(engine)
    snapshots = SourceSnapshots(engine)

    def create(*, skip=False, lock=True, network=False):
        raw = {
            "app/go.mod": (PROFILE_DIR / "go.mod").read_bytes(),
            _SRC: (_FIXTURE / "normalize.go").read_bytes(),
            _TEST: (_FIXTURE / "normalize_test.go").read_bytes(),
        }
        if skip:
            raw[_TEST] = raw[_TEST].replace(
                b"func TestNegative(t *testing.T) {\n",
                b'func TestNegative(t *testing.T) {\n\tt.Skip("sealed skip fixture")\n',
            )
        if network:
            raw["app/go.mod"] += b"\nrequire example.org/other v1.0.0\n"
        if lock:
            raw["app/go.sum"] = (PROFILE_DIR / "go.sum").read_bytes()
        intake = Intake()
        for name, content in raw.items():
            intake.add_bytes(intake.register(name), content)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = False
        saved = snapshots.create(
            intake.finish(),
            "folder",
            "go",
            decisions,
            Policy(dict.fromkeys(CONSENT_KINDS, _POLICY), 1),
            Mutation(_ACTOR, "source-go"),
        )
        scope = Scope(
            project_id=saved["project_id"],
            version_id=saved["version_id"],
            analysis_id="analysis:f14-go",
            run_id="run:f14-go",
            source_revision=git_tree_id(raw),
            baseline_sha256=saved["manifest_sha256"],
        )
        Workflow(engine).create_run(scope, Mutation(_ACTOR, "run-go"))
        metadata = snapshots.describe(_ACTOR, scope.version_id)
        (component,) = route(metadata["manifest"]).components
        case_ids = [
            "case:" + sha256(("example.org/genesis/f14go/Test" + name).encode()).hexdigest()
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
        assert image, "approved .Go sandbox image required"
    return SandboxWorker(fixture[0], DockerSandbox(image), _POLICY)


def _run(fixture, operation, *, real=True):
    _, scope, component, frozen, *_ = fixture
    return _worker(fixture, real=real).execute(
        actor_id=_ACTOR,
        scope=scope,
        operation=operation,
        argv=(),
        frozen=frozen,
        go_component=component,
    )


def test_real_go_build_test_coverage(fixture):
    case = fixture()
    build = _run(case, "build")
    tested = _run(case, "test")
    assert build.go and build.go.facts["build"]["status"] == "PASSED", json.loads(build.receipt)
    assert build.go.facts["vet"]["status"] == "PASSED", build.go.facts
    assert tested.go, json.loads(tested.receipt)
    assert tested.go.facts["test"] == {
        "outcome": "PASSED",
        "total": 2,
        "passed": 2,
        "failed": 0,
        "skipped": 0,
    }, tested.go.facts
    coverage = tested.go.facts["coverage"]
    assert coverage["percent"] == 100 and coverage["covered"] > 0, tested.go.facts
    assert coverage["paths"] == [_SRC]
    assert tested.go.facts["environment_sha256"] == build.go.facts["environment_sha256"]
    caps = {
        record.capability: record
        for record in tested.evidence.records
        if record.kind == "Capability"
    }
    assert caps["test"].tool.tool_id == "go-test"
    assert caps["coverage"].tool.tool_id == "go-cover"
    assert caps["safe_patch"].status == "UNAVAILABLE"


def test_real_skipped_go_test_cannot_pass(fixture):
    result = _run(fixture(skip=True), "test")
    assert result.go, json.loads(result.receipt)
    assert result.go.facts["test"]["skipped"] == 1, result.go.facts
    assert result.go.facts["test"]["outcome"] == "UNVERIFIED"
    assert result.go.facts["coverage"]["percent"] is None


def test_missing_module_lock(fixture):
    no_lock = _run(fixture(lock=False), "test", real=False)
    assert no_lock.result.reason == "GO_MODULE_OR_LOCK_MISSING"
    assert no_lock.go is None


def test_unapproved_module_resolution_is_reported(fixture):
    network = _run(fixture(network=True), "test", real=False)
    assert network.result.reason == "GO_MODULE_NETWORK_REQUIRED"
    assert network.go is None


def test_runtime_absence_never_measures_zero(fixture):
    no_runtime = _run(fixture(), "test", real=False)
    assert no_runtime.result.reason == "SANDBOX_UNAVAILABLE"
    assert no_runtime.go.facts["coverage"]["percent"] is None
    assert no_runtime.go.facts["test"]["outcome"] == "UNVERIFIED"


def _candidate(fixture, baseline, replacement):
    snapshots, scope, _, frozen, raw, manifest = fixture
    original = raw[_SRC]
    with snapshots.workspace(_ACTOR, scope.version_id, "candidate") as work:
        analysis = analyze_snapshot(work.path, manifest, scope.baseline_sha256, scope).bundle
    (target,) = (
        record
        for record in analysis.records
        if record.kind == "Finding" and record.rule_id == "go-redundant-bool-comparison"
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
        id="selection:f14-go",
        selected_finding_ids=[target.id],
        snapshots=[snapshot],
        baseline_test_result_ids=[baseline_test.id],
        eligibility="ELIGIBLE",
        reasons=[],
        fingerprint=selection_fingerprint(scope, [snapshot]),
        actor_id=_ACTOR,
        created_at=base["recorded_at"],
        approval_ref="approval:f14-go-test",
    )
    bundle = analysis.model_copy(
        update={
            "records": [*analysis.records, *baseline_records, selection],
            "artifacts": [*analysis.artifacts, *baseline.evidence.artifacts],
            "test_suites": [frozen.suite],
        }
    )
    expected = original.replace(b"nonnegative == false", b"!nonnegative")
    if replacement:
        expected = expected.replace(b"return 0", b"return -1")
    change = "".join(
        unified_diff(
            original.decode().splitlines(True),
            expected.decode().splitlines(True),
            "a/input.go",
            "b/input.go",
        )
    )
    source = next(item for item in analysis.files if item.path == _SRC)
    diff, changes = validate_diff(
        change, {"input.go": redact_source(source, original, frozenset())}, Limits()
    )
    artifact = Artifact(
        id="artifact:go-diff",
        sha256=sha256(diff).hexdigest(),
        media_type="text/x-diff",
        redaction="MASKED",
    )
    attempt = Attempt(
        id="attempt:f14-go",
        job_id="job:f14-go",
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
            "id": "patch:f14-go",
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
    draft = PatchDraft(
        candidate, attempt, artifact, diff, "Simplify boolean comparison.", 1, 1, "1" * 64
    )
    return bundle, policy, draft


@pytest.mark.parametrize("regression", [False, True], ids=["pass", "regression"])
def test_real_go_candidate(fixture, regression):
    case = fixture()
    snapshots, scope, component, frozen, raw, _ = case
    before = snapshots.download(_ACTOR, scope.version_id)
    baseline = _run(case, "test")
    assert baseline.go and baseline.go.facts["test"]["outcome"] == "PASSED"
    bundle, policy, draft = _candidate(case, baseline, regression)
    result = CandidateValidator(_worker(case, real=True)).validate(
        actor_id=_ACTOR,
        baseline=bundle,
        draft=draft,
        policy=policy,
        quality_paths=(_SRC,),
        go=GoPilot(component, frozen),
    )
    assert snapshots.download(_ACTOR, scope.version_id) == before
    assert frozen.verify(raw)[_TEST] == sha256(raw[_TEST]).hexdigest()
    assert result.validation is not None, result.reasons
    assert result.validation.build_status == "PASSED", result.facts
    assert result.validation.quality_outcome == "IMPROVED", result.facts
    assert result.validation.behavior_status == ("FAILED" if regression else "PASSED"), result.facts
    assert result.validation.security_status in {"CLEAN", "FINDINGS"}, result.reasons
    evidence = [json.loads(raw) for raw in result.artifact_payloads.values()]
    (security,) = (
        item
        for item in evidence
        if isinstance(item, dict) and "comparable" in item and "new_finding_ids" in item
    )
    scanned = {item["tool"]: item["included"] for item in security["baseline"]}
    assert security["comparable"]
    assert _SRC in scanned["semgrep"]
    assert "app/go.mod" in scanned["osv-scanner"]
    assert result.applicability == ("REJECTED" if regression else "APPLICABLE"), result.reasons
    if regression:
        assert "REGRESSION" in result.reasons
        assert result.facts["candidate_tests"]["test"]["failed"] == 1
    assert validate_bundle(result.bundle, patch_policy=policy)
