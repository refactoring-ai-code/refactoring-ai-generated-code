"""Exercise approval and ZIP access separately from the real combined regression."""

import asyncio
import io
import json
import os
import secrets
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from difflib import unified_diff
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_f11_candidates import (
    _ACTOR,
    _AFTER,
    _BEFORE,
    _POLICY,
    _SRC,
)
from test_f11_candidates import prepare as prepare
from test_f11_retry import ScriptedProvider, _input, _run

from backend.analyzers.security.scanners import scan_tool
from backend.app.main import app
from backend.core.workflow import Gate, State, utc_now
from backend.refactoring.patch_scope import Limits, redact_source, validate_diff
from backend.refactoring.retry.service import RetryRequests
from backend.storage.database import state_write
from backend.storage.input_schema import snapshots as snapshot_rows
from backend.storage.source_snapshots import CONSENT_KINDS
from backend.storage.state_schema import approvals
from backend.validation.candidates import analysis
from backend.validation.candidates.analysis import Measurements
from backend.validation.candidates.service import _run_regression
from backend.validation.candidates.workspace import manifest_bytes
from backend.validation.finalize.merge import PatchCollision, combine
from backend.validation.finalize.validation import CombinedValidator


def _draft(template, file, source, old, new, suffix):
    assert source.count(old) == 1
    revised = source.replace(old, new)
    diff = "".join(unified_diff(source.decode().splitlines(keepends=True),
                                revised.decode().splitlines(keepends=True), "a/x", "b/x"))
    rendered, changes = validate_diff(
        diff, {"x": redact_source(file, source, frozenset())}, Limits(),
    )
    candidate_id = f"patch:{suffix}"
    artifact = template.artifact.model_copy(update={
        "id": f"artifact:{suffix}", "sha256": sha256(rendered).hexdigest(),
    })
    attempt = template.attempt.model_copy(update={"artifact_ids": [artifact.id]})
    candidate = template.candidate.model_copy(update={
        "id": candidate_id, "diff_artifact_id": artifact.id, "diff_sha256": artifact.sha256,
        "changed_files": changes,
    })
    return replace(template, candidate=candidate, attempt=attempt, artifact=artifact, diff=rendered)


def _sources(download):
    with zipfile.ZipFile(io.BytesIO(download[1])) as archive:
        return {path: archive.read(path) for path in archive.namelist()}


def test_disjoint_same_file_and_collision(prepare, tmp_path):
    _, baseline, admitted, policy, _, original = prepare()
    before = _sources(original)
    source = before[_SRC]
    first = _draft(admitted, baseline.files[0], source, _BEFORE, _AFTER, "first")
    second = _draft(admitted, baseline.files[0], source, b"return available;",
                    b"return (available);", "second")
    target = tmp_path / _SRC
    target.parent.mkdir(parents=True)
    target.write_bytes(source)
    result = combine(tmp_path, before, (first, second), policy)
    assert result[_SRC] == source.replace(_BEFORE, _AFTER).replace(
        b"return available;", b"return (available);",
    )
    assert combine(tmp_path, before, (second, first), policy) == result
    conflict = _draft(admitted, baseline.files[0], source, _BEFORE,
                      b"int remaining = available + quantity;", "conflict")
    with pytest.raises(PatchCollision):
        combine(tmp_path, before, (first, conflict), policy)
    assert target.read_bytes() == result[_SRC]


def test_real_linux_individual_pass_combined_regression(prepare, monkeypatch):
    service, baseline, admitted, policy, pilot, original = prepare(real=True)
    monkeypatch.setattr(analysis, "scan_tool", scan_tool)
    before = _sources(original)
    source = before[_SRC]
    edits = (
        (b"return available;", b"return available + "
         b"(stock.getClass() == java.util.LinkedHashMap.class ? 1 : 0);"),
        (b"new HashMap<>()", b"new java.util.LinkedHashMap<>()"),
    )
    drafts = []
    for index, (old, new) in enumerate(edits):
        drafts.append(_draft(admitted, baseline.files[0], source, old, new, f"interaction-{index}"))
        after = {**before, _SRC: source.replace(old, new)}
        identity = {"scope": baseline.scope, "recorded_at": utc_now(),
                    "subject_sha256": sha256(manifest_bytes(after)).hexdigest()}
        measured = _run_regression(service.sandbox, pilot, before, after, identity, Measurements())
        assert (measured.build, measured.behavior) == ("PASSED", "PASSED"), measured
        assert measured.facts["candidate_tests"]["passed"] == 11
        assert measured.facts["candidate_tests"]["skipped"] == 0

    result = CombinedValidator(service.sandbox, service.quality).validate(
        _ACTOR, baseline, tuple(drafts), pilot,
    )
    assert result.state == State.UNVERIFIED
    assert result.verdict == "REJECTED"
    assert result.archive is None
    assert "COMBINED_REGRESSION" in result.reasons
    proof = result.evidence["validation"]
    assert proof["validation_scope"] == "COMBINED"
    assert proof["workspace_kind"] == "FRESH_V0_COMBINATION"
    assert proof["build_status"] == "PASSED"
    assert proof["behavior_status"] == "FAILED"
    assert result.evidence["regression"]["candidate_tests"]["failed"] > 0
    assert result.evidence["regression"]["candidate_tests"]["skipped"] == 0
    assert service.sandbox.snapshots.download(_ACTOR, baseline.scope.version_id) == original


def _persist_candidate(prepared):
    provider = ScriptedProvider([_AFTER])
    service, registry, request, options, _ = _input(prepared, provider)
    worker = RetryRequests(service, registry, request.egress)
    status, result = asyncio.run(_run(worker, request, options))
    assert result is not None, status
    assert result.for_final_approval() is not None, result.status


def _client(prepared, monkeypatch):
    snapshots = prepared[0].sandbox.snapshots
    actors = {_ACTOR: secrets.token_hex(32), "actor:other": secrets.token_hex(32)}
    monkeypatch.setenv("GENESIS_DATABASE_PATH", snapshots.engine.url.database)
    monkeypatch.setenv("GENESIS_INPUT_ACTOR_DIGESTS", json.dumps({
        actor: sha256(token.encode()).hexdigest() for actor, token in actors.items()
    }))
    monkeypatch.setenv("GENESIS_INPUT_POLICY", json.dumps({
        "versions": dict.fromkeys(CONSENT_KINDS, _POLICY), "retention_days": 1,
    }))
    return TestClient(app, base_url="https://testserver"), {
        actor: {"Authorization": f"Bearer {token}"} for actor, token in actors.items()
    }


@pytest.mark.parametrize("missing_cpd", [False, True])
def test_approval_api_owner_replay_and_download(prepare, monkeypatch, missing_cpd):
    # Java and security run on Linux. Quality receipts remain controlled inputs
    # for the HTTP, publication and missing-CPD assertions.
    prepared = prepare(real=True, retry=True)
    monkeypatch.setattr(analysis, "scan_tool", scan_tool)
    service, baseline, _, _, _, original = prepared
    _persist_candidate(prepared)
    monkeypatch.setenv("GENESIS_SANDBOX_IMAGE_ID", os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"])

    class QualityPair:
        def run(self, root, paths):
            pmd, = service.quality.run(root, paths)
            cpd = f'<pmd-cpd pmdVersion="{pmd.version}" />'.encode()
            return (pmd,) if missing_cpd else (
                pmd, replace(pmd, tool_id="cpd", raw=cpd, report_sha256=sha256(cpd).hexdigest()),
            )

    monkeypatch.setattr("backend.validation.finalize.validation.QualityAnalyzer", QualityPair)
    client, headers = _client(prepared, monkeypatch)
    prefix = f"/api/analyses/{baseline.scope.analysis_id}"
    endpoint = prefix + "/patch-approval"
    owner, other = headers[_ACTOR], headers["actor:other"]

    with client:
        assert client.get(endpoint, headers={"X-Genesis-Explorer": "1"}).status_code == 401
        assert client.get(endpoint, headers=other).status_code == 404
        snapshot = client.get(endpoint, headers=owner)
        assert snapshot.status_code == 200, snapshot.text
        body = snapshot.json()
        proposal = {"schema_version": "1.0.0", "scope": body["scope"],
                    "snapshot_id": body["snapshot_id"], "selected": body["choices"]}
        key = {**owner, "Idempotency-Key": "f12-approval"}
        assert client.post(endpoint, headers=other | {"Idempotency-Key": "foreign"},
                           json=proposal).status_code == 404
        stale = {**proposal, "snapshot_id": "snapshot:stale"}
        assert client.post(endpoint, headers=key, json=stale).status_code == 409
        changed = {**proposal, "selected": [{**body["choices"][0], "diff_sha256": "0" * 64}]}
        assert client.post(endpoint, headers=key, json=changed).status_code == 409
        wrong_job = {**proposal, "selected": [{**body["choices"][0], "job_id": "job:stale"}]}
        assert client.post(endpoint, headers=key, json=wrong_job).status_code == 409

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: client.post(endpoint, headers=key, json=proposal),
                                      range(2)))
        complete = next((response for response in responses if response.status_code == 200), None)
        assert complete is not None, [response.text for response in responses]
        assert all(response.status_code in (200, 202) for response in responses)
        assert client.post(endpoint, headers=key, json=proposal).content == complete.content
        assert client.post(endpoint, headers=key, json=stale).status_code == 409
        receipt = complete.json()
        assert receipt["combined_validation"] is not None, receipt
        assert receipt["combined_validation"]["validation_scope"] == "COMBINED"
        assert receipt["combined_validation"]["security_execution_status"] == "COMPLETED"
        assert receipt["combined_validation"]["security_status"] == "CLEAN"
        assert client.get(endpoint, headers=owner).content == complete.content

        if missing_cpd:
            report = client.get(prefix + "/report", headers=owner)
            assert report.status_code == 200
            assert report.json()["state"] == "UNVERIFIED"
            assert report.json()["zip_artifact_id"] is None
            assert receipt["state"] == "UNVERIFIED"
            assert receipt["verdict"] == "INCOMPLETE"
            assert "STATIC_SCAN_INCOMPLETE" in receipt["reasons"]
            assert receipt["artifact_id"] is None
            denied = prefix + "/artifacts/artifact:unavailable/download"
            assert client.get(denied, headers=owner).status_code == 404
        else:
            assert receipt["state"] == "FINALIZED", receipt["reasons"]
            assert receipt["verdict"] == "VALIDATED"
            download = prefix + f'/artifacts/{receipt["artifact_id"]}/download'
            assert client.get(download, headers=other).status_code == 404
            result = client.get(download, headers=owner)
            assert result.status_code == 200
            assert client.get(download, headers=owner).content == result.content
            assert receipt["artifact_id"] == f"artifact:{sha256(result.content).hexdigest()}"
            expected = _sources(original)
            expected[_SRC] = expected[_SRC].replace(_BEFORE, _AFTER)
            assert _sources((None, result.content)) == expected
        snapshots = service.sandbox.snapshots
        assert snapshots.download(_ACTOR, baseline.scope.version_id) == original
        if not missing_cpd:
            with state_write(snapshots.engine) as db:
                db.execute(snapshot_rows.update().values(expires_at="2000-01-01T00:00:00.000000Z"))
            assert snapshots.purge_expired() == 1
            history = client.get("/api/analyses/history", headers=owner).json()["runs"]
            assert history[0]["run_id"] == baseline.scope.run_id
            assert history[0]["report_available"] is False
            assert client.get(prefix + "/report", headers=owner).status_code == 404
            assert client.get(download, headers=owner).status_code == 404
    with snapshots.engine.connect() as db:
        count = db.scalar(select(func.count()).select_from(approvals).where(
            approvals.c.run_id == baseline.scope.run_id, approvals.c.gate == Gate.PATCH_APPROVAL,
        ))
    assert count == 1
