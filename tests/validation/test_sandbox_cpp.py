"""Real Clang, CMake/CTest, coverage, and F11 tests in the F06 environment."""

import json
import os
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

import pytest
import rfc8785

from backend.analyzers.security.scanners import scan_tool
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
from backend.language_adapters.cpp.adapter import run_sources
from backend.language_adapters.router import route
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.patch_scope import Limits, redact_source, validate_diff
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SourceSnapshots
from backend.validation.candidates.service import CandidateValidator, CppPilot
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import FrozenTests, SandboxWorker

_ACTOR = "actor:f14-cpp"
_POLICY = "f14-cpp-v1"
_SRC = "src/normalize.cpp"
_TEST = "tests/test_main.cpp"
_FIXTURE = Path(__file__).with_name("fixtures") / "f14-cpp"
_TEMPLATE = Path(__file__).resolve().parents[1] / "contracts/fixtures/core.json"


def _files():
    return {file.relative_to(_FIXTURE).as_posix(): file.read_bytes()
            for file in _FIXTURE.rglob("*") if file.is_file()}


@pytest.fixture
def fixture(tmp_path):
    engine = state_engine(tmp_path / "cpp.db")
    migrate_state(engine)
    snapshots = SourceSnapshots(engine)

    def create(*, skip=False):
        raw = _files()
        if skip:
            raw[_TEST] = raw[_TEST].replace(
                b"    const bool value", b"    if (!expected) { return 77; }\n    const bool value",
            )
        intake = Intake()
        for name, content in raw.items():
            intake.add_bytes(intake.register(name), content)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = False
        saved = snapshots.create(
            intake.finish(), "folder", "cpp", decisions,
            Policy(dict.fromkeys(CONSENT_KINDS, _POLICY), 1), Mutation(_ACTOR, "source-cpp"),
        )
        scope = Scope(
            project_id=saved["project_id"], version_id=saved["version_id"],
            analysis_id="analysis:f14-cpp", run_id="run:f14-cpp", source_revision=git_tree_id(raw),
            baseline_sha256=saved["manifest_sha256"],
        )
        Workflow(engine).create_run(scope, Mutation(_ACTOR, "run-cpp"))
        metadata = snapshots.describe(_ACTOR, scope.version_id)
        (component,) = route(metadata["manifest"]).components
        case_ids = ["case:" + sha256(name.encode()).hexdigest() for name in ("disabled", "enabled")]
        manifest = rfc8785.dumps({
            "files": [{"path": _TEST, "sha256": sha256(raw[_TEST]).hexdigest()}],
            "case_ids": case_ids,
        })
        digest = sha256(manifest).hexdigest()
        suite = FrozenSuite(id=f"suite:{digest}", sha256=digest, case_ids=case_ids)
        return snapshots, scope, component, FrozenTests(suite, manifest), raw, metadata["manifest"]

    try:
        yield create
    finally:
        engine.dispose()


def _runtime():
    image = os.getenv("GENESIS_TEST_SANDBOX_IMAGE_ID")
    assert image, "approved C++ sandbox image required"
    return DockerSandbox(image)


def _worker(fixture, *, real):
    return SandboxWorker(fixture[0], _runtime() if real else DockerSandbox(None), _POLICY)


def _run(fixture, operation, *, real=True):
    _, scope, component, frozen, *_ = fixture
    return _worker(fixture, real=real).execute(
        actor_id=_ACTOR, scope=scope, operation=operation, argv=(),
        frozen=frozen, cpp_component=component,
    )


def test_real_cpp_analysis_resolves_overload_and_crlf_coordinates():
    from backend.language_adapters.go.adapter import scalar_range

    files = _files()
    files[_SRC] = files[_SRC].replace(b"\n", b"\r\n")
    paths = tuple(path for path in files if path.endswith((".cpp", ".hpp")))
    report, reason = run_sources("", paths, files, _runtime())
    assert report, reason
    by_path = {row["path"]: row for row in report["files"]}
    assert by_path[_SRC]["includes"] == ["include/normalize.hpp"]
    assert "-DGENESIS_OFFSET=2" in by_path[_SRC]["flags"]
    actual = [row for row in by_path["src/scale.cpp"]["symbols"] if row[2] == "scale"]
    assert {row[3] for row in actual} == {"int (int)", "double (double)"}
    target = next(row[0] for row in actual if row[3] == "int (int)")
    call = next(row for row in by_path[_SRC]["calls"] if row[1] == target)
    source = files[_SRC]
    definition, = [d for d in by_path[_SRC]["definitions"] if d[1] == _SRC]
    assert definition[4] is True
    assert source[definition[2]:definition[3]] == source[source.index(b"bool normalize"):].strip()
    assert source[call[3]:call[4]] == b"scale(GENESIS_OFFSET)"
    column = source.splitlines()[3].decode().index("scale") + 1
    assert scalar_range(source, call[3:5]) == (4, column, 4, column + len("scale(GENESIS_OFFSET)"))


@pytest.mark.parametrize("failure", ["header", "syntax"])
def test_real_cpp_analysis_fails_closed(failure):
    files = _files()
    paths = tuple(path for path in files if path.endswith((".cpp", ".hpp")))
    if failure == "header":
        files[_SRC] = files[_SRC].replace(b'"normalize.hpp"', b'"missing.hpp"')
    else:
        files[_SRC] += b"\nvoid invalid(;\n"
    report, reason = run_sources("", paths, files, _runtime())
    assert report is None
    assert reason == ("CPP_HEADER_UNAVAILABLE" if failure == "header" else "CPP_SYNTAX_UNVERIFIED")


def test_runtime_absence_never_measures_zero(fixture):
    result = _run(fixture(), "test", real=False)
    assert result.result.reason == "SANDBOX_UNAVAILABLE"
    assert result.cpp.facts["coverage"]["percent"] is None
    assert result.cpp.facts["test"]["outcome"] == "UNVERIFIED"


def test_real_cpp_scanners(tmp_path):
    raw = {"probe.cpp": b"void read(char* buffer) { gets(buffer); }\n"}
    receipt = scan_tool("semgrep", tmp_path, raw, None)
    assert receipt.status == "COMPLETED", receipt.reason
    assert [(item.path, item.rule) for item in receipt.observations] == [
        ("probe.cpp", "genesis.cpp.unbounded-input"),
    ]

    manifest = "cpp-dependencies.spdx.json"
    offline = scan_tool(
        "osv-scanner", tmp_path, {manifest: _files()[manifest]},
        Path(os.environ["GENESIS_OSV_CACHE"]),
    )
    assert offline.status == "COMPLETED", offline.reason
    assert offline.included == (manifest,)


def test_spdx_preserves_debian_source_version():
    from urllib.parse import unquote

    package, = json.loads(_files()["cpp-dependencies.spdx.json"])["packages"]
    version = package["versionInfo"]
    assert version.startswith("1:")
    locator = unquote(package["externalRefs"][0]["referenceLocator"])
    assert locator.split("@", 1)[1].split("?", 1)[0] == version
    assert "distro=debian-13" in locator


def test_real_cpp_build_test_coverage(fixture):
    case = fixture()
    build = _run(case, "build")
    tested = _run(case, "test")
    assert build.cpp and build.cpp.facts["build"]["status"] == "PASSED", (
        json.loads(build.receipt), build.result.cpp_report,
    )
    assert tested.cpp, (json.loads(tested.receipt), tested.result.cpp_report)
    assert tested.cpp.facts["test"] == {
        "outcome": "PASSED", "total": 2, "passed": 2, "failed": 0, "skipped": 0,
    }, tested.cpp.facts
    coverage = tested.cpp.facts["coverage"]
    assert 0 < coverage["covered"] <= coverage["total"], tested.cpp.facts
    assert coverage["paths"] == [_SRC, "src/scale.cpp"]
    assert tested.cpp.facts["environment_sha256"] == build.cpp.facts["environment_sha256"]
    assert tested.cpp.facts["tools"]["llvm-cov"] == "19.1.7"


def test_real_cpp_skipped_ctest_cannot_pass(fixture):
    result = _run(fixture(skip=True), "test")
    assert result.cpp, json.loads(result.receipt)
    assert result.cpp.facts["test"]["skipped"] == 1, result.cpp.facts
    assert result.cpp.facts["test"]["outcome"] == "UNVERIFIED"
    assert result.cpp.facts["coverage"]["percent"] is None


def _candidate(fixture, baseline, replacement):
    snapshots, scope, _, frozen, raw, manifest = fixture
    original = raw[_SRC]
    with snapshots.workspace(_ACTOR, scope.version_id, "candidate") as work:
        analysis = analyze_snapshot(work.path, manifest, scope.baseline_sha256, scope).bundle
    (target,) = (
        record
        for record in analysis.records
        if record.kind == "Finding" and record.rule_id == "readability-simplify-boolean-expr"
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
        id="selection:f14-cpp",
        selected_finding_ids=[target.id],
        snapshots=[snapshot],
        baseline_test_result_ids=[baseline_test.id],
        eligibility="ELIGIBLE",
        reasons=[],
        fingerprint=selection_fingerprint(scope, [snapshot]),
        actor_id=_ACTOR,
        created_at=base["recorded_at"],
        approval_ref="approval:f14-cpp-test",
    )
    bundle = analysis.model_copy(
        update={
            "records": [*analysis.records, *baseline_records, selection],
            "artifacts": [*analysis.artifacts, *baseline.evidence.artifacts],
            "test_suites": [frozen.suite],
        }
    )
    expected = original.replace(b"enabled == true", b"false" if replacement else b"enabled")
    change = "".join(
        unified_diff(
            original.decode().splitlines(True),
            expected.decode().splitlines(True),
            "a/input.cpp",
            "b/input.cpp",
        )
    )
    source = next(item for item in analysis.files if item.path == _SRC)
    diff, changes = validate_diff(
        change, {"input.cpp": redact_source(source, original, frozenset())}, Limits()
    )
    artifact = Artifact(
        id="artifact:cpp-diff",
        sha256=sha256(diff).hexdigest(),
        media_type="text/x-diff",
        redaction="MASKED",
    )
    attempt = Attempt(
        id="attempt:f14-cpp",
        job_id="job:f14-cpp",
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
            "id": "patch:f14-cpp",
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
def test_real_cpp_candidate(fixture, regression):
    case = fixture()
    snapshots, scope, component, frozen, raw, _ = case
    before = snapshots.download(_ACTOR, scope.version_id)
    baseline = _run(case, "test")
    assert baseline.cpp and baseline.cpp.facts["test"]["outcome"] == "PASSED"
    bundle, policy, draft = _candidate(case, baseline, regression)
    result = CandidateValidator(_worker(case, real=True)).validate(
        actor_id=_ACTOR,
        baseline=bundle,
        draft=draft,
        policy=policy,
        quality_paths=(_SRC, "src/scale.cpp"),
        cpp=CppPilot(component, frozen),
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
    assert "cpp-dependencies.spdx.json" in scanned["osv-scanner"]
    assert result.applicability == ("REJECTED" if regression else "APPLICABLE"), result.reasons
    if regression:
        assert "REGRESSION" in result.reasons
        assert result.facts["candidate_tests"]["test"]["failed"] == 1
    assert validate_bundle(result.bundle, patch_policy=policy)
