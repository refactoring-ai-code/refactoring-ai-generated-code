"""End-to-end Java acceptance on the verified Linux Docker boundary."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from backend.core.schemas.models import Scope
from backend.core.schemas.validation import canonical_sha256, validate_bundle
from backend.core.workflow import Mutation, Workflow
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SourceSnapshots
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import FrozenTests, SandboxWorker, _encode
from backend.validation.test_adapters.java_pilot import FIXED_TEST, POM, SOURCE
from backend.validation.test_adapters.java_reports import observed_tests

ROOT = Path(__file__).resolve().parents[2]
CHAR = Path(__file__).with_name("characterization")
ACTOR = "actor:f06-java-acceptance"
CONSENT = "f06-java-acceptance-v1"
BASE = "f59deb7b4873c8fdc37282d306b0150a713c2132"


@pytest.fixture(scope="module")
def runtime():
    image = os.environ.get("GENESIS_TEST_SANDBOX_IMAGE_ID")
    if not image:
        pytest.fail("GENESIS_TEST_SANDBOX_IMAGE_ID is required for real Java acceptance.")
    return DockerSandbox(image)


@pytest.fixture(scope="module")
def pilot(tmp_path_factory, runtime):
    db = tmp_path_factory.mktemp("f06-java") / "state.db"
    engine = state_engine(db)
    migrate_state(engine)
    snapshots = SourceSnapshots(engine)

    def register(label, source=None):
        intake = Intake()
        for name in (POM, SOURCE, FIXED_TEST):
            data = source if name == SOURCE and source is not None else (ROOT / name).read_bytes()
            intake.add_bytes(intake.register(name), data)
        versions = dict.fromkeys(CONSENT_KINDS, CONSENT)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = False
        snapshot = snapshots.create(
            intake.finish(), "snippet", "java", decisions, Policy(versions, 1),
            Mutation(ACTOR, f"snapshot-{label}"),
        )
        scope = Scope(
            project_id=snapshot["project_id"], version_id=snapshot["version_id"],
            analysis_id=f"analysis:{label}", run_id=f"run:{label}",
            source_revision=os.getenv("GITHUB_SHA", BASE),
            baseline_sha256=snapshot["manifest_sha256"],
        )
        Workflow(engine).create_run(scope, Mutation(ACTOR, f"run-{label}"))
        return scope

    try:
        yield SandboxWorker(snapshots, runtime, CONSENT), register, db
    finally:
        engine.dispose()


def invoke(worker, scope, operation, *, frozen=None, characterization=None):
    return worker.execute(
        actor_id=ACTOR, scope=scope, operation=operation, argv=(), java_pilot=True,
        frozen=frozen, characterization=characterization,
    )


@pytest.fixture(scope="module")
def characterized(pilot):
    worker, register, _ = pilot
    scope = register("baseline")
    source = (CHAR / "InventoryCharacterizationTest.java").read_bytes()
    result = invoke(worker, scope, "characterize", characterization=source)
    assert result.java is not None, json.loads(result.receipt)["reason"]
    assert result.java.facts["test"]["outcome"] == "PASSED", result.java.facts
    suite, = validate_bundle(result.evidence).test_suites
    assert result.java.frozen_manifest is not None
    return scope, source, result, FrozenTests(suite, result.java.frozen_manifest)


def test_real_fixed_pilot_discovers_ten_cases_and_line_coverage(pilot):
    worker, register, _ = pilot
    result = invoke(worker, register("fixed"), "characterize")
    assert result.java is not None
    assert result.java.facts["test"]["outcome"] == "PASSED", result.java.facts
    assert result.java.facts["test"]["passed"] == 10
    assert result.java.facts["coverage"]["target_met"] is True
    assert result.java.facts["coverage"]["denominator"] > 0


def test_real_characterization_passes_v0_then_matches_raw_seal(characterized):
    _, source, result, frozen = characterized
    report = result.java.facts["test"]
    assert report["total"] == report["passed"] == 11
    assert report["failed"] == report["skipped"] == 0
    expected_case = "case:" + canonical_sha256([
        "org.genesis.pilot.InventoryCharacterizationTest",
        "caseDistinctIdentifiersTrackSeparateStock",
    ])
    assert expected_case in frozen.suite.case_ids
    assert frozen.suite.sha256 == sha256(frozen.manifest).hexdigest()
    assert frozen.manifest == (CHAR / "frozen-suite.json").read_bytes()
    assert sha256(source).hexdigest() in frozen.manifest.decode("ascii")
    assert result.java.facts["coverage"]["percent"] >= 80
    assert result.java.facts["report_sha256"]["jacoco"] is not None


def run_worker(scope, source, frozen, db, runtime, *, baseline_scope=None):
    request = {
        "actor_id": ACTOR, "scope": scope.model_dump(mode="json"), "operation": "test",
        "java_pilot": True, "characterization": source.decode("utf-8"),
        "frozen": {
            "suite": frozen.suite.model_dump(mode="json"),
            "manifest": frozen.manifest.decode("utf-8"),
        },
    }
    if baseline_scope is not None:
        request["baseline_scope"] = baseline_scope.model_dump(mode="json")
    return subprocess.run(
        [sys.executable, "-B", "-m", "backend.workers.sandbox"],
        input=json.dumps(request), text=True, capture_output=True, timeout=130,
        check=False, cwd=ROOT,
        env={
            **os.environ, "GENESIS_DATABASE_PATH": str(db),
            "GENESIS_SANDBOX_IMAGE_ID": runtime.image_id,
            "GENESIS_SANDBOX_CONSENT_VERSION": CONSENT,
        },
    )


def test_worker_entry_point_reuses_the_same_frozen_inventory(characterized, pilot, runtime):
    scope, source, result, frozen = characterized
    _, _, db = pilot
    call = run_worker(scope, source, frozen, db, runtime)
    assert call.returncode == 0, call.stderr
    response = json.loads(call.stdout)
    assert response["java"]["test"]["cases"] == json.loads(json.dumps(
        result.java.facts["test"]["cases"],
    ))
    bundle = validate_bundle(response["evidence"])
    assert bundle.test_suites == [frozen.suite]
    outcomes = [record.outcome for record in bundle.records if record.kind == "TestResult"]
    assert outcomes == ["PASSED"]


def test_real_build_only_leaves_behavior_unverified(pilot):
    worker, register, _ = pilot
    result = invoke(worker, register("build"), "build")
    assert result.result.status == "COMPLETED", result.receipt
    assert result.java.facts["test"]["reason"] == "BUILD_ONLY"
    assert result.java.facts["test"]["outcome"] == "UNVERIFIED"
    assert result.java.facts["coverage"]["percent"] is None
    assert all(record.kind != "TestResult" for record in result.evidence.records)


def test_worker_records_regression_only_with_a_comparable_baseline(pilot, characterized, runtime):
    worker, register, db = pilot
    _, char, _, frozen = characterized
    original = (ROOT / SOURCE).read_bytes()
    changed = original.replace(b"stock.put(itemId, remaining);", b"stock.put(itemId, available);")
    assert changed != original
    scope = register("controlled-failure", changed)
    result = invoke(worker, scope, "test", frozen=frozen, characterization=char)
    assert result.result.reason == "TEST_COMMAND_NONZERO", result.receipt
    assert result.java.facts["test"]["reason"] == "BASELINE_COMPARISON_UNVERIFIED"
    baseline_scope = register("regression-baseline")
    call = run_worker(scope, char, frozen, db, runtime, baseline_scope=baseline_scope)
    assert call.returncode == 1, call.stderr
    response = json.loads(call.stdout)
    assert response["receipt"]["behavior_status"] == "FAILED"
    assert response["java"]["test"]["reason"] == "REGRESSION"
    candidate = validate_bundle(response["evidence"])
    baseline = validate_bundle(response["baseline_evidence"])
    assert candidate.scope == scope and baseline.scope == baseline_scope
    first, = [record for record in baseline.records if record.kind == "TestResult"]
    failure, = [record for record in candidate.records if record.kind == "TestResult"]
    assert first.outcome == "PASSED" and failure.outcome == "FAILED"
    assert failure.reason == "REGRESSION"
    assert first.suite_sha256 == failure.suite_sha256 == frozen.suite.sha256
    assert response["java"]["test"]["baseline_test_result_id"] == first.id
    assert failure.failed > 0 and failure.skipped == 0 and failure.total == 11


def test_real_missing_tool_and_unconfigured_isolation_fail_closed(runtime):
    payload = _encode(("/nonexistent-genesis-test-tool",), {"input.txt": b"fixture"}, {})
    missing = runtime.execute(payload)
    assert missing.reason == "COMMAND_UNAVAILABLE"
    assert observed_tests(missing, "test", []).outcome == "UNVERIFIED"
    unavailable = DockerSandbox(None).execute(payload)
    assert unavailable.reason == "SANDBOX_UNAVAILABLE"
    assert observed_tests(unavailable, "test", []).outcome == "UNVERIFIED"


def test_modified_frozen_test_is_rejected_before_execution(pilot, characterized):
    worker, _, _ = pilot
    scope, char, _, frozen = characterized
    result = invoke(worker, scope, "test", frozen=frozen, characterization=char + b"\n")
    assert result.result.reason == "SOURCE_OR_FROZEN_INTEGRITY"
    assert json.loads(result.receipt)["behavior_status"] == "UNVERIFIED"
    assert result.result.container_exit_code is None


def test_report_transport_rejects_a_link_in_the_guest(runtime):
    probe = """
from pathlib import Path

report = Path("experiments/original-ai-code/java-inventory-v0/target/surefire-reports")
report.mkdir(parents=True)
(report / "TEST-example.xml").symlink_to("/etc/os-release")
"""
    payload = _encode(
        ("/usr/local/bin/python", "-IB", "-c", probe), {"input.txt": b"fixture"}, {},
        collect_java_reports=True,
    )
    result = runtime.execute(payload, collect_java_reports=True)
    assert result.status == "COMPLETED"
    assert result.report_status == "INVALID"
    assert result.java_reports is None
