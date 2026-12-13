"""Real fixture runs and negative JS/TS evidence paths through SandboxWorker."""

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
from backend.validation.sandbox.docker import DockerSandbox, RuntimeResult
from backend.validation.sandbox.service import FrozenTests, SandboxWorker

_ACTOR = "actor:f14-jsts-acceptance"
_POLICY = "f14-jsts-acceptance-v1"


@pytest.fixture
def subject(tmp_path):
    engine = state_engine(tmp_path / "jsts.db")
    migrate_state(engine)
    snapshots = SourceSnapshots(engine)

    def create(ext="js", mode="pass", *, locked=True):
        fixture_test = f"app/tests/clamp.test.{ext}"
        source = f"app/src/clamp.{ext}"
        annotation = ": number" if ext == "ts" else ""
        test_call = "test.skip" if mode == "skip" else "test"
        expected = 5 if mode == "fail" else 4
        package = {"name": "clamp-fixture", "version": "1.0.0", "type": "module"}
        files = {
            "app/package.json": rfc8785.dumps(package),
            source: (
                f"export function clamp(value{annotation}) {{\n"
                "  if (value < 0) return 0;\n"
                "  return value;\n"
                "}\n"
            ).encode(),
            fixture_test: (
                f"import {{ clamp }} from '../src/clamp.{ext}';\n"
                "test('negative', () => expect(clamp(-3)).toBe(0));\n"
                f"{test_call}('nonnegative', () => expect(clamp(4)).toBe({expected}));\n"
            ).encode(),
            "outside/package.json": b'{"name":"unrelated"}',
            f"outside/unrelated.{ext}": b"export const value = 2;\n",
        }
        if locked:
            lock = {
                "name": package["name"], "version": package["version"], "lockfileVersion": 3,
                "requires": True, "packages": {"": {
                    "name": package["name"], "version": package["version"],
                }},
            }
            files["app/package-lock.json"] = rfc8785.dumps(lock)
        intake = Intake()
        for name, raw in files.items():
            intake.add_bytes(intake.register(name), raw)
        decisions = dict.fromkeys(CONSENT_KINDS, True)
        decisions["cloud_transmission"] = False
        language = "typescript" if ext == "ts" else "javascript"
        snapshot = snapshots.create(
            intake.finish(), "folder", language, decisions,
            Policy(dict.fromkeys(CONSENT_KINDS, _POLICY), 1), Mutation(_ACTOR, "snapshot-jsts"),
        )
        scope = Scope(
            project_id=snapshot["project_id"], version_id=snapshot["version_id"],
            analysis_id="analysis:f14-jsts", run_id="run:f14-jsts",
            source_revision=os.getenv("GITHUB_SHA", "7bdea10856cb3fc1b8a697bc89fb9d3141e1fc45"),
            baseline_sha256=snapshot["manifest_sha256"],
        )
        Workflow(engine).create_run(scope, Mutation(_ACTOR, "run-jsts"))
        plan = route(snapshots.describe(_ACTOR, scope.version_id)["manifest"])
        component, = [item for item in plan.components if item.root == "app"]
        case_ids = [
            "case:" + sha256(f"tests/clamp.test.{ext}\0{name}".encode()).hexdigest()
            for name in ("negative", "nonnegative")
        ]
        manifest = rfc8785.dumps({
            "files": [{"path": fixture_test, "sha256": sha256(files[fixture_test]).hexdigest()}],
            "case_ids": case_ids,
        })
        digest = sha256(manifest).hexdigest()
        suite = FrozenSuite(id=f"suite:{digest}", sha256=digest, case_ids=case_ids)
        return snapshots, scope, component, FrozenTests(suite, manifest)

    try:
        yield create
    finally:
        engine.dispose()


def _run(subject, runtime):
    snapshots, scope, component, frozen = subject
    return SandboxWorker(snapshots, runtime, _POLICY).execute(
        actor_id=_ACTOR, scope=scope, operation="test", argv=(),
        frozen=frozen, jsts_component=component,
    )


@pytest.mark.parametrize(("ext", "mode", "expected"), [
    ("js", "pass", "PASSED"), ("ts", "pass", "PASSED"),
    ("js", "fail", "FAILED"), ("ts", "skip", "UNVERIFIED"),
])
def test_real_vitest_and_v8_in_approved_sandbox(subject, ext, mode, expected):
    image = os.getenv("GENESIS_TEST_SANDBOX_IMAGE_ID")
    assert image, "approved JS/TS sandbox image required"
    outcome = _run(subject(ext, mode), DockerSandbox(image))
    assert outcome.result.status in ("COMPLETED", "FAILED"), json.loads(outcome.receipt)
    assert outcome.jsts is not None
    data = outcome.jsts.facts
    assert data["test"]["outcome"] == expected
    assert data["test"]["total"] == 2
    assert data["test"]["failed"] == int(mode == "fail")
    assert data["test"]["skipped"] == int(mode == "skip")
    assert json.loads(outcome.receipt)["behavior_status"] == expected
    bundle = validate_bundle(outcome.evidence)
    caps = {item.capability: item for item in bundle.records if item.kind == "Capability"}
    assert caps["test"].tool.tool_id == "vitest"
    assert caps["safe_patch"].status == "NOT_IMPLEMENTED"
    if mode == "pass":
        assert data["coverage"]["percent"] == 100.0 and data["coverage"]["covered"] > 0
        assert caps["coverage"].tool.tool_id == "@vitest/coverage-v8"
        assert caps["coverage"].evidence_ids != caps["test"].evidence_ids
    if mode == "skip":
        assert data["coverage"]["percent"] is None and caps["coverage"].status == "UNAVAILABLE"
    if ext == "ts":
        assert data["build"]["status"] == "PASSED"
        assert caps["build"].tool.tool_id == "typescript-compiler"
        assert caps["build"].evidence_ids != caps["test"].evidence_ids


def test_missing_runtime_or_lock_cannot_supply_measurements(subject):
    data = subject(locked=False)
    outcome = _run(data, DockerSandbox(None))
    assert outcome.result.reason == "JSTS_PACKAGE_LOCK_MISSING"
    assert outcome.jsts is None


def test_approved_manifest_without_runtime_stays_unverified(subject):
    outcome = _run(subject("ts"), DockerSandbox(None))
    assert outcome.result.reason == "SANDBOX_UNAVAILABLE"
    assert outcome.jsts is not None
    assert outcome.jsts.facts["test"]["outcome"] == "UNVERIFIED"
    assert outcome.jsts.facts["coverage"]["percent"] is None


def test_missing_coverage_stays_unmeasured_and_other_component_is_not_sent(subject):
    case = subject()
    suite = case[-1].suite

    class RecordedRuntime:
        def execute(self, payload, *, collect_jsts_reports):
            request = json.loads(payload[4:])
            assert collect_jsts_reports is True
            assert request["jsts_reports"] is True
            assert all(path.startswith("app/") for path in request["files"])
            assert set(request["frozen"]) == set(request["files"])
            return RuntimeResult(
                "COMPLETED", "COMMAND_EXITED_ZERO", engine_version="29.6.2",
                environment_sha256="a" * 64,
                container_exit_code=0, report_status="COLLECTED",
                jsts_report=json.dumps({
                    "node": "24.22.2", "build": None,
                    "test": {
                        "version": "5.1.0", "complete": True, "exit_code": 0,
                        "cases": [[item, "PASSED"] for item in suite.case_ids],
                    },
                    "coverage": None,
                }).encode(),
            )

    outcome = _run(case, RecordedRuntime())
    assert outcome.jsts.facts["test"]["outcome"] == "PASSED"
    assert outcome.jsts.facts["coverage"]["percent"] is None
    cap = next(item for item in outcome.evidence.records if
               item.kind == "Capability" and item.capability == "coverage")
    assert cap.status == "UNAVAILABLE" and not cap.evidence_ids
