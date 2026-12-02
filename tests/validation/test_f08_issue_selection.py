"""Prove Gate 1 from authenticated upload through real PMD and isolated frozen JUnit."""

import json
import os
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import pytest
from sqlalchemy import func, select

from backend.analyzers.quality.distribution import CACHE, install_distribution, installed_libraries
from backend.analyzers.security.snapshot import git_tree_id
from backend.api.issue_analysis import run_analysis
from backend.api.issue_selection import PILOT_SUITE_SHA256
from backend.app.main import app
from backend.core.schemas.models import IssueSelection, ResultEnvelope
from backend.core.schemas.validation import finding_fingerprint, selection_fingerprint
from backend.core.workflow import State
from backend.storage.state_schema import analysis_results, approvals, issue_selections, jobs
from backend.tests.test_issue_selection import (
    ACTOR,
    CONSENT_VERSION,
    ORIGIN,
    browser_session,
)
from backend.tests.test_issue_selection import gate_api as gate_api
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.test_adapters.java_pilot import FIXED_TEST, POM, SOURCE

ROOT = Path(__file__).resolve().parents[2]
SOURCE_BYTES = (ROOT / SOURCE).read_bytes()
EXPLORER = {"X-Genesis-Explorer": "1"}


@pytest.fixture
def real_tools(monkeypatch):
    image = os.environ.get("GENESIS_TEST_SANDBOX_IMAGE_ID")
    assert image, "The sealed F06 Docker sandbox image is required."
    if java_home := os.environ.get("JAVA_HOME_21_X64"):
        monkeypatch.setenv("JAVA_HOME", java_home)
    if installed_libraries(CACHE) is None:
        install_distribution()
    return DockerSandbox(image)


def upload(client, owner, label, source, *, dynamic=True):
    files = {
        POM: (ROOT / POM).read_bytes(),
        SOURCE: source,
        FIXED_TEST: (ROOT / FIXED_TEST).read_bytes(),
    }
    response = client.post(
        "/api/projects",
        headers={**owner, "Idempotency-Key": label},
        json={
            "kind": "folder",
            "selected_language": "java",
            "files": [
                {"path": path, "data_base64": b64encode(data).decode("ascii")}
                for path, data in files.items()
            ],
            "consents": {
                "terms": {"version": CONSENT_VERSION, "granted": True},
                "retention": {"version": CONSENT_VERSION, "granted": True},
                "cloud_transmission": {"version": CONSENT_VERSION, "granted": False},
                "dynamic_execution": {"version": CONSENT_VERSION, "granted": dynamic},
            },
        },
    )
    assert response.status_code == 201, response.text
    return response.json(), files


def draft(bundle, finding, *, actor=ACTOR, test_ids=None):
    snapshots = [{"finding_id": finding.id, "fingerprint": finding_fingerprint(finding)}]
    return IssueSelection(
        schema_version="1.0.0",
        kind="IssueSelection",
        id="selection:client-proposal",
        scope=bundle.scope,
        subject_sha256=bundle.scope.baseline_sha256,
        recorded_at="2026-12-02T00:00:00Z",
        selected_finding_ids=[finding.id],
        baseline_test_result_ids=test_ids
        or [row.id for row in bundle.records if row.kind == "TestResult"],
        snapshots=snapshots,
        fingerprint=selection_fingerprint(bundle.scope, snapshots),
        actor_id=actor,
        created_at="2026-12-02T00:00:00Z",
        approval_ref="approval:client-proposal",
        eligibility="ELIGIBLE",
        reasons=[],
    ).model_dump(mode="json")


def database_effects(store):
    with store.engine.connect() as db:
        return tuple(
            db.scalar(select(func.count()).select_from(table))
            for table in (
                issue_selections,
                approvals,
                jobs,
            )
        )


def analyze(client, owner, version, real_tools, expected_state):
    store = app.state.input_service.snapshots
    analysis_id, state = run_analysis(
        store,
        ACTOR,
        version["version_id"],
        real_tools,
        CONSENT_VERSION,
    )
    assert state == expected_state
    assert analysis_id.startswith("analysis:")
    endpoint = f"/api/analyses/{analysis_id}"
    result = client.get(endpoint + "/findings", headers=owner)
    assert result.status_code == 200, result.text
    bundle = ResultEnvelope.model_validate(result.json()).data
    assert bundle.mode == "INTERCHANGE"
    assert bundle.scope.analysis_id == analysis_id
    assert bundle.scope.version_id == version["version_id"]
    assert bundle.scope.project_id == version["project_id"]
    assert bundle.scope.baseline_sha256 == version["manifest_sha256"]
    return store, endpoint, bundle


def test_real_upload_analysis_frozen_baseline_and_idempotent_selection(gate_api, real_tools):
    client, owner, other = gate_api
    source = SOURCE_BYTES.replace(
        b"        return available;", b"        int spare = 1;\n        return available;"
    )
    version, originals = upload(client, owner, "quality-upload", source)
    store, endpoint, bundle = analyze(
        client, owner, version, real_tools, State.AWAITING_ISSUE_SELECTION
    )
    assert bundle.scope.source_revision == git_tree_id(originals)
    (finding,) = [
        row
        for row in bundle.records
        if row.kind == "Finding" and row.rule_id == "pmd/java/bestpractices/UnusedLocalVariable"
    ]
    assert finding.tool.version == "7.29.0"
    (test,) = [row for row in bundle.records if row.kind == "TestResult"]
    assert test.suite_sha256 == PILOT_SUITE_SHA256
    assert test.total == test.passed == 11 and test.failed == test.skipped == 0
    location = next(row for row in bundle.records if row.id == finding.location_ids[0])
    source_url = endpoint + "/files/" + location.file_id
    assert client.get(source_url, headers=other).status_code == 404
    assert client.get(endpoint + "/findings", headers=other).status_code == 404
    assert (
        client.post(
            endpoint + "/issue-selections",
            json=draft(bundle, finding),
            headers={**other, "Idempotency-Key": "other-key"},
        ).status_code
        == 404
    )

    browser_session(client, owner)
    response = client.get(endpoint + "/findings", headers=EXPLORER)
    assert response.headers["X-Genesis-Baseline"] == "PASS"
    assert response.headers["X-Genesis-Actor"] == ACTOR
    assert client.get(source_url, headers=EXPLORER).content == source
    headers = {"Origin": ORIGIN, "Idempotency-Key": "one-selection"}
    selection_url = endpoint + "/issue-selections"
    proposal = draft(bundle, finding)
    forged = {**proposal, "actor_id": "actor:other"}
    assert client.post(selection_url, json=forged, headers=headers).status_code == 403
    forged = {**proposal, "selected_finding_ids": ["finding:foreign-security"]}
    assert client.post(selection_url, json=forged, headers=headers).status_code == 409
    forged = {**proposal, "fingerprint": "0" * 64}
    assert client.post(selection_url, json=forged, headers=headers).status_code == 409
    assert database_effects(store) == (0, 0, 0)

    def send():
        return client.post(selection_url, json=proposal, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, simultaneous = [future.result() for future in (pool.submit(send), pool.submit(send))]
    sequential = send()
    approvals_seen = []
    for result in (first, simultaneous, sequential):
        assert result.status_code == 200, result.text
        (selection,) = [
            item
            for item in ResultEnvelope.model_validate(result.json()).data.records
            if isinstance(item, IssueSelection)
        ]
        approvals_seen.append(selection)
    saved = approvals_seen[0]
    assert all(selection == saved for selection in approvals_seen)
    assert saved.id != proposal["id"] and saved.approval_ref != proposal["approval_ref"]
    assert saved.scope == bundle.scope
    assert saved.snapshots[0].fingerprint == finding_fingerprint(finding)
    assert saved.fingerprint == selection_fingerprint(saved.scope, saved.snapshots)
    assert saved.baseline_test_result_ids == [test.id]
    assert (
        client.post(
            selection_url,
            headers=headers,
            json={
                **proposal,
                "fingerprint": "0" * 64,
            },
        ).status_code
        == 409
    )

    assert database_effects(store) == (1, 1, 0)
    with store.engine.connect() as db:
        (snapshot,) = db.execute(select(issue_selections.c.snapshot)).scalars()
        (receipt,) = db.execute(select(analysis_results.c.baseline_receipt)).scalars()
        assert IssueSelection.model_validate_json(snapshot) == saved
        assert json.loads(receipt)["manifest_sha256"] == version["manifest_sha256"]
        assert json.loads(receipt)["frozen_suite_sha256"] == PILOT_SUITE_SHA256
        assert json.loads(receipt)["behavior_status"] == "PASSED"
    restored = ResultEnvelope.model_validate(
        client.get(endpoint + "/findings", headers=EXPLORER).json(),
    )
    assert saved in restored.data.records
    for entry in version["manifest"]["files"]:
        assert entry["sha256"] == sha256(originals[entry["path"]]).hexdigest()


@pytest.mark.parametrize(
    ("dynamic", "expected"),
    [
        (True, State.BASELINE_FAILURE),
        (False, State.UNVERIFIED),
    ],
)
def test_real_baseline_failure_or_missing_consent_blocks_gate(
    gate_api, real_tools, dynamic, expected
):
    client, owner, _ = gate_api
    source = SOURCE_BYTES.replace(
        b"        return available;", b"        int spare = 1;\n        return -42;"
    )
    version, _ = upload(client, owner, "blocked-upload", source, dynamic=dynamic)
    store, endpoint, bundle = analyze(client, owner, version, real_tools, expected)
    finding = next(row for row in bundle.records if row.kind == "Finding")
    response = client.get(endpoint + "/findings", headers=owner)
    assert response.headers["X-Genesis-Baseline"] == "BLOCKED"
    tests = [row for row in bundle.records if row.kind == "TestResult"]
    if dynamic:
        assert len(tests) == 1 and tests[0].outcome == "FAILED" and tests[0].failed > 0
    else:
        assert not tests
    response = client.post(
        endpoint + "/issue-selections",
        headers={**owner, "Idempotency-Key": "blocked-choice"},
        json=draft(bundle, finding, test_ids=[row.id for row in tests] or ["test:unverified"]),
    )
    assert response.status_code == 422
    assert database_effects(store) == (0, 0, 0)
