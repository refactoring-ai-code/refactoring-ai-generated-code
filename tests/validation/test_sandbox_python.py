"""Real F14-PY tools through the consent-bound sandbox, with a frozen test suite."""

import json
import os
from hashlib import sha256

import pytest
import rfc8785

from backend.core.schemas.models import Scope
from backend.core.schemas.models import TestSuite as FrozenSuite
from backend.core.schemas.validation import validate_bundle
from backend.core.workflow import Mutation, Workflow
from backend.language_adapters.router import route
from backend.storage.database import migrate_state, state_engine
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SourceSnapshots
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import FrozenTests, SandboxWorker

_ACTOR = "actor:f14-python-acceptance"
_POLICY = "f14-python-acceptance-v1"
_TEST = "app/tests/test_clamping.py"
_SOURCE = "app/clamping.py"
_CASES = ("test_negative", "test_nonnegative")
_FILES = {
    "app/pyproject.toml": b"",
    _SOURCE: b"def clamp(value):\n    if value < 0:\n        return 0\n    return value\n",
    _TEST: b"""\
from clamping import clamp


def test_negative():
    assert clamp(-3) == 0


def test_nonnegative():
    assert clamp(4) == 4
""",
}


@pytest.fixture
def subject(tmp_path):
    engine = state_engine(tmp_path / "python.db")
    migrate_state(engine)
    snapshots = SourceSnapshots(engine)
    try:
        intake = Intake()
        for name, raw in _FILES.items():
            intake.add_bytes(intake.register(name), raw)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = False
        snapshot = snapshots.create(
            intake.finish(), "snippet", "python", decisions,
            Policy(dict.fromkeys(CONSENT_KINDS, _POLICY), 1), Mutation(_ACTOR, "snapshot-python"),
        )
        scope = Scope(
            project_id=snapshot["project_id"], version_id=snapshot["version_id"],
            analysis_id="analysis:f14-python", run_id="run:f14-python",
            source_revision=os.getenv("GITHUB_SHA", "bf322026866c5fc03c3ed8e7db1157ebebf2c1cc"),
            baseline_sha256=snapshot["manifest_sha256"],
        )
        Workflow(engine).create_run(scope, Mutation(_ACTOR, "run-python"))
        component, = route(snapshots.describe(_ACTOR, scope.version_id)["manifest"]).components
        cases = ["case:" + sha256(f"{_TEST}::{name}".encode()).hexdigest() for name in _CASES]
        manifest = rfc8785.dumps({
            "files": [{"path": _TEST, "sha256": sha256(_FILES[_TEST]).hexdigest()}],
            "case_ids": cases,
        })
        digest = sha256(manifest).hexdigest()
        suite = FrozenSuite(id=f"suite:{digest}", sha256=digest, case_ids=cases)
        yield snapshots, scope, component, FrozenTests(suite, manifest)
    finally:
        engine.dispose()


def _run(subject, runtime):
    snapshots, scope, component, frozen = subject
    return SandboxWorker(snapshots, runtime, _POLICY).execute(
        actor_id=_ACTOR, scope=scope, operation="test", argv=(),
        frozen=frozen, python_component=component,
    )


def test_real_python_sandbox_runs_pytest_and_measures_coverage(subject):
    image = os.getenv("GENESIS_TEST_SANDBOX_IMAGE_ID")
    assert image, "GENESIS_TEST_SANDBOX_IMAGE_ID is required for real Python acceptance"
    outcome = _run(subject, DockerSandbox(image))
    assert outcome.result.status == "COMPLETED", json.loads(outcome.receipt)
    assert outcome.python is not None
    assert json.loads(outcome.receipt)["behavior_status"] == "PASSED"
    assert outcome.python.facts["test"] == {
        "outcome": "PASSED", "total": 2, "passed": 2, "failed": 0, "skipped": 0,
    }
    coverage = outcome.python.facts["coverage"]
    assert coverage == {"covered": 4, "statements": 4, "percent": 100.0}
    assert outcome.python.facts["report_sha256"].keys() == {"pytest", "coverage.py"}

    bundle = validate_bundle(outcome.evidence)
    caps = {item.capability: item for item in bundle.records if item.kind == "Capability"}
    assert caps["test"].status == caps["coverage"].status == "SUPPORTED"
    assert caps["test"].tool.tool_id == "pytest" and caps["test"].tool.version == "9.2.0"
    assert caps["coverage"].tool.tool_id == "coverage.py"
    assert caps["coverage"].tool.version == "7.18.0"
    assert caps["test"].evidence_ids != caps["coverage"].evidence_ids
    assert caps["safe_patch"].status == "NOT_IMPLEMENTED"


def test_missing_sandbox_keeps_test_and_coverage_unavailable(subject):
    outcome = _run(subject, DockerSandbox(None))
    assert outcome.result.reason == "SANDBOX_UNAVAILABLE"
    assert outcome.python is not None
    assert outcome.python.facts["test"]["outcome"] == "UNVERIFIED"
    caps = {item.capability: item for item in outcome.evidence.records if item.kind == "Capability"}
    for name in ("test", "coverage"):
        assert caps[name].status == "UNAVAILABLE" and not caps[name].evidence_ids
    assert not any(item.kind in ("TestResult", "Metric") for item in outcome.evidence.records)


def test_python_rejects_case_ids_different_from_frozen_manifest(subject):
    snapshots, scope, component, original = subject
    case = "case:" + "0" * 64
    suite = original.suite.model_copy(update={"case_ids": [case]})
    outcome = _run((snapshots, scope, component, FrozenTests(suite, original.manifest)),
                   DockerSandbox(None))
    assert outcome.result.reason == "SOURCE_OR_FROZEN_INTEGRITY"
    assert outcome.evidence is None and outcome.python is None
