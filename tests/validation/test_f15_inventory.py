"""Mixed profiles are local verification inputs, never release authorizations."""

import os
from dataclasses import replace
from hashlib import sha256

import pytest
from test_f08_issue_selection import gate_api as gate_api
from test_f14_mix_sandbox import ACTOR, CONSENT, known_suite, seal
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot

from backend.core.workflow import Mutation, Workflow
from backend.storage.input_validation import Intake
from backend.storage.source_snapshots import CONSENT_KINDS, Policy, SnapshotCorrupt
from backend.validation.candidates.workspace import manifest_bytes
from backend.validation.finalize.mixed import (
    Boundary,
    bind_inventory,
    regressions,
    verify_derivative,
)
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import SandboxWorker


@pytest.fixture(scope="module")
def sample(mixed_snapshot):
    store, original, raw, _ = mixed_snapshot
    roots = ("service", "client", "web")
    files = {k: v for k, v in raw.items() if k.split("/")[0] in roots}
    intake = Intake()
    for path, content in files.items():
        intake.add_bytes(intake.register(path), content)
    consent = dict.fromkeys(CONSENT_KINDS, True)
    consent["cloud_transmission"] = False
    saved = store.create(
        intake.finish(),
        "folder",
        "python",
        consent,
        Policy(dict.fromkeys(CONSENT_KINDS, CONSENT), 1),
        Mutation(ACTOR, "mixed-v1"),
    )
    scope = original.model_copy(
        update={
            "project_id": saved["project_id"],
            "version_id": saved["version_id"],
            "run_id": "run:mixed-v1",
            "analysis_id": "analysis:mixed-v1",
            "baseline_sha256": saved["manifest_sha256"],
        }
    )
    Workflow(store.engine).create_run(scope, Mutation(ACTOR, "run-mixed-v1"))
    suites = {root: seal(files, *known_suite(root)) for root in roots}
    plan = bind_inventory(store, ACTOR, scope, "selection:one", suites, ())
    after = dict(files)
    for path in ("service/score.py", "client/src/score.js", "web/src/score.ts"):
        after[path] = (
            files[path].replace(b"max(value, 0)", b"max(0, value)")
            if path.endswith(".py")
            else files[path].replace(b"max(0, value)", b"max(value, 0)")
        )
        assert files[path] != after[path]
    return store, files, suites, plan, after


def test_inventory_rejects_gaps_and_wrong_roots(sample):
    store, _, suites, plan, _ = sample
    for bad in ({}, {**suites, "service": suites["web"]}, {**suites, "extra": suites["web"]}):
        with pytest.raises(SnapshotCorrupt):
            bind_inventory(store, ACTOR, plan.scope, plan.selection, bad, ())
    edge = Boundary("web", "service", "GET /score")
    linked = bind_inventory(store, ACTOR, plan.scope, plan.selection, suites, (edge,))
    assert linked.digest != plan.digest
    with pytest.raises(SnapshotCorrupt):
        bind_inventory(store, ACTOR, plan.scope, plan.selection, suites, (edge, edge))


def test_derivative_is_bound_to_frozen_tests_owner_and_selection(sample):
    _, before, _, plan, after = sample
    args = dict(actor=ACTOR, scope=plan.scope, selection=plan.selection)
    assert (
        verify_derivative(plan, before, after, **args) == sha256(manifest_bytes(after)).hexdigest()
    )
    for changes in (
        dict(actor="actor:other"),
        dict(selection="selection:other"),
        dict(scope=plan.scope.model_copy(update={"run_id": "run:other"})),
    ):
        with pytest.raises(SnapshotCorrupt):
            verify_derivative(plan, before, after, **{**args, **changes})
    for path in ("client/package.json", "service/tests/test_score.py", "extra"):
        with pytest.raises(SnapshotCorrupt):
            verify_derivative(plan, before, {**after, path: b"changed"}, **args)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("container_exit_code", False),
        ("container_exit_code", 0.0),
        ("container_exit_code", 1),
        ("command_sha256", "x" * 64),
        ("command_sha256", []),
        ("image_id", "latest"),
        ("image_id", "sha256:" + "a" * 63),
    ],
)
def test_mixed_runtime_fields(key, value):
    from backend.validation.finalize.mixed import _valid_test_runtime

    receipt = {
        "container_exit_code": 0,
        "command_sha256": "f" * 64,
        "image_id": "sha256:" + "a" * 64,
    }
    assert _valid_test_runtime(receipt)
    assert not _valid_test_runtime({**receipt, key: value})


def test_real_combination_and_regression(sample, monkeypatch):
    from backend.validation.finalize import mixed

    check = mixed._check_script_receipts
    checked = []

    def check_and_replay(data, scope, profile, paths, original, candidate, digest):
        args = (scope, profile, paths, original, candidate, digest)
        check(data, *args)
        checked.append(profile.root)
        with pytest.raises(SnapshotCorrupt, match="damaged"):
            check(replace(data, payloads={}), *args)
        with pytest.raises(SnapshotCorrupt, match="Incomplete"):
            check(replace(data, records=[]), *args)
        with pytest.raises(SnapshotCorrupt, match="Mismatched"):
            check(data, scope, profile, paths, original, candidate, "f" * 64)

    monkeypatch.setattr(mixed, "_check_script_receipts", check_and_replay)
    store, before, _, plan, after = sample
    worker = SandboxWorker(
        store, DockerSandbox(os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"]), CONSENT
    )
    args = dict(actor=ACTOR, scope=plan.scope, selection=plan.selection)
    subject, results = regressions(worker, plan, after, **args)
    assert subject == sha256(manifest_bytes(after)).hexdigest()
    assert set(results) == {"service", "client", "web"}
    assert sorted(checked) == ["client", "service", "web"]
    broken = {
        **after,
        "client/src/score.js": before["client/src/score.js"].replace(
            b"Math.max(0, value)", b"value"
        ),
    }
    with pytest.raises(SnapshotCorrupt, match="regression incomplete or failed"):
        regressions(worker, plan, broken, **args)


def test_real_internal_preview(sample):
    import io
    from zipfile import ZipFile

    from backend.validation.finalize.mixed import script_preview

    store, before, _, plan, after = sample
    worker = SandboxWorker(
        store, DockerSandbox(os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"]), CONSENT
    )
    result = script_preview(
        worker, plan, after, actor=ACTOR, scope=plan.scope, selection=plan.selection
    )
    assert result.inventory_sha256 == plan.digest
    assert [root for root, _, _ in result.evidence] == ["client", "service", "web"]
    assert all(regression and security for _, regression, security in result.evidence)
    assert result.subject_sha256 == sha256(manifest_bytes(after)).hexdigest()
    assert result.archive_sha256 == sha256(result.archive).hexdigest()
    with ZipFile(io.BytesIO(result.archive)) as archive:
        assert archive.namelist() == sorted(before)
        assert {name: archive.read(name) for name in archive.namelist()} == after
    assert store.download(ACTOR, plan.scope.version_id)[0] == plan.scope.baseline_sha256
    with pytest.raises(SnapshotCorrupt, match="boundary"):
        script_preview(
            worker,
            replace(plan, edges=(Boundary("web", "service", "HTTP"),)),
            after,
            actor=ACTOR,
            scope=plan.scope,
            selection=plan.selection,
        )


def test_seven_root_upload_and_regression(gate_api, mixed_snapshot):
    from base64 import b64encode

    from test_f08_issue_selection import ACTOR as owner_id
    from test_f08_issue_selection import CONSENT_VERSION

    from backend.api.issue_analysis import _pilot_inputs, snapshot_scope
    from backend.app.main import app
    from backend.validation.finalize.mixed import script_preview
    from backend.validation.test_adapters.java_pilot import FIXED_TEST, UPLOADED_POM

    client, owner, _ = gate_api
    _, _, raw, components = mixed_snapshot
    roots = {"service", "client", "web", "cpp", "go", "dotnet"}
    assert set(components) == roots | {"", "ui"}
    suites = {root: seal(raw, *known_suite(root)) for root in roots}
    suites[""] = _pilot_inputs()[0]
    # The original React UI lacks a sealed test suite. Never drop it from an upload.
    with pytest.raises(SnapshotCorrupt, match="Missing or ambiguous"):
        bind_inventory(mixed_snapshot[0], ACTOR, mixed_snapshot[1], "selection:all", suites, ())
    # Construct an independent seven-root test input before authenticated upload.
    files = {p: v for p, v in raw.items() if not p.startswith("ui/") and p != "service-links.json"}
    response = client.post(
        "/api/projects",
        headers={**owner, "Idempotency-Key": "mixed-seven"},
        json={
            "kind": "folder",
            "selected_language": "java",
            "files": [{"path": p, "data_base64": b64encode(v).decode()} for p, v in files.items()],
            "consents": {
                k: {"version": CONSENT_VERSION, "granted": k != "cloud_transmission"}
                for k in CONSENT_KINDS
            },
        },
    )
    assert response.status_code == 201
    store = app.state.input_service.snapshots
    version = response.json()["version_id"]
    baseline = store.download(owner_id, version)
    scope = snapshot_scope(store.describe(owner_id, version), files)
    Workflow(store.engine).create_run(scope, Mutation(owner_id, "seven-run"))
    edges = (Boundary("dotnet", "go", "HTTP response schema"), Boundary("go", "cpp", "native ABI"))
    with pytest.raises(SnapshotCorrupt, match="Invalid mixed Java pilot"):
        bind_inventory(
            store, owner_id, scope, "selection:seven", {**suites, "": suites["go"]}, edges
        )
    with pytest.raises(SnapshotCorrupt, match="Unverified service boundary"):
        bind_inventory(store, owner_id, scope, "selection:seven", suites, edges[:1])
    plan = bind_inventory(store, owner_id, scope, "selection:seven", suites, edges)
    args = {"actor": owner_id, "scope": scope, "selection": plan.selection}
    for path in (FIXED_TEST, UPLOADED_POM):
        with pytest.raises(SnapshotCorrupt, match="Java pilot integrity"):
            verify_derivative(plan, files, {**files, path: files[path] + b" "}, **args)
    after = dict(files)
    after["service/score.py"] = files["service/score.py"].replace(
        b"max(value, 0)", b"max(0, value)"
    )
    worker = SandboxWorker(
        store, DockerSandbox(os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"]), CONSENT_VERSION
    )
    subject, results = regressions(
        worker, plan, after, actor=owner_id, scope=scope, selection=plan.selection
    )
    assert subject == sha256(manifest_bytes(after)).hexdigest()
    assert set(results) == set(suites)
    with pytest.raises(SnapshotCorrupt, match="boundary"):
        script_preview(worker, plan, after, **args)
    assert store.download(owner_id, version) == baseline


def test_preflight_replay_distinguishes_records_from_suite_identity():
    from types import SimpleNamespace

    from backend.validation.finalize.mixed_delivery import _comparison

    plan = SimpleNamespace(digest="a" * 64)
    before = {"components": {"": ["test:first"]}, "security": "CLEAN", "boundaries": "abc"}
    fingerprint = _comparison(plan, before)
    assert _comparison(plan, {**before, "components": {"": ["test:second"]}}) == fingerprint
    for changed in (
        {"components": {"": []}},
        {"components": {"other": ["test:first"]}},
        {"security": "INCOMPLETE"},
        {"boundaries": "xyz"},
    ):
        assert _comparison(plan, {**before, **changed}) != fingerprint
    assert _comparison(SimpleNamespace(digest="b" * 64), before) != fingerprint


def test_mixed_scan_refuses_unregistered_script_dependencies(mixed_snapshot):
    from backend.validation.finalize.mixed_delivery import _scan

    files = dict(mixed_snapshot[2])
    files["service/requirements.txt"] = b"example==1"
    with pytest.raises(SnapshotCorrupt):
        _scan(files, b"{}")
