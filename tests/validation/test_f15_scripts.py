"""Frozen baseline/derivative comparisons on a real mixed Docker snapshot."""

import os
from hashlib import sha256

import pytest
from test_f14_mix_sandbox import ACTOR, known_suite, seal
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot

from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.candidates.scripts import ScriptPilot, script_pair
from backend.validation.candidates.workspace import manifest_bytes
from backend.validation.sandbox.docker import DockerSandbox


@pytest.mark.parametrize(("root", "target", "old", "fixed", "broken"), [
    ("service", "service/score.py", b"max(value, 0)", b"max(0, value)", b"min(value, 0)"),
    ("client", "client/src/score.js", b"Math.max(0, value)", b"Math.max(value, 0)", b"value"),
    ("web", "web/src/score.ts", b"Math.max(0, value)", b"Math.max(value, 0)", b"value"),
])
def test_script_behavior_and_regression(mixed_snapshot, root, target, old, fixed, broken):
    store, scope, raw, components = mixed_snapshot
    metadata = store.describe(ACTOR, scope.version_id)
    image = os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"]
    runtime = DockerSandbox(image)
    path, names = known_suite(root)
    pilot = ScriptPilot(components[root], seal(raw, path, names))
    original = manifest_bytes(raw)
    assert old in raw[target]
    for change, expected in ((fixed, "PASSED"), (broken, "FAILED")):
        derivative = {**raw, target: raw[target].replace(old, change)}
        subject = sha256(manifest_bytes(derivative)).hexdigest()
        (baseline, left), (trial, right), compilation = script_pair(
            runtime, pilot, metadata, scope, raw, derivative, subject,
        )
        assert baseline.result.environment_sha256 == trial.result.environment_sha256
        assert baseline.result.environment_sha256
        assert left.facts["test"]["outcome"] == "PASSED"
        assert right.facts["test"]["outcome"] == expected
        assert right.facts["test"]["skipped"] == 0
        assert right.bundle.records[0].subject_sha256 == subject
        if expected == "PASSED":
            assert right.facts["coverage"]["percent"] >= left.facts["coverage"]["percent"]
        if root == "web":
            assert right.facts["build"]["status"] == "PASSED"
        else:
            assert compilation.result.status == "COMPLETED"
            assert compilation.result.container_exit_code == 0
            assert compilation.evidence.records[0].subject_sha256 == subject
    with pytest.raises(SnapshotCorrupt):
        script_pair(runtime, pilot, metadata, scope, raw, {**raw, path: b""}, subject)
    assert manifest_bytes(raw) == original
