"""Positive Gate 2 acceptance with actual Java, quality and scanner receipts."""

import asyncio
import io
import json
import os
from base64 import b64encode
from difflib import unified_diff
from hashlib import sha256
from zipfile import ZipFile

import test_f08_issue_selection
from test_f08_issue_selection import (
    ACTOR,
    CONSENT_VERSION,
    ROOT,
    SOURCE_BYTES,
    analyze,
    draft,
)

from backend.api.issue_analysis import _pilot_inputs
from backend.app.main import app
from backend.core.schemas.validation import PatchPolicy, canonical_sha256
from backend.core.workflow import State
from backend.refactoring.conflicts.dag import Job, TaskDAG
from backend.refactoring.context.gate1 import load_approval
from backend.refactoring.patch_manager import Egress, PatchManager
from backend.refactoring.patch_scope import Limits
from backend.refactoring.providers import Generation
from backend.refactoring.retry.ledger import RetryLedger, ValidationReceipt
from backend.reporting import routes as reporting_routes
from backend.storage.database import state_write
from backend.storage.input_schema import snapshots
from backend.storage.source_snapshots import CONSENT_KINDS
from backend.validation.candidates.pilot import JavaPilot
from backend.validation.candidates.service import CandidateValidator
from backend.validation.sandbox import service as sandbox_service
from backend.validation.sandbox.service import SandboxWorker
from backend.validation.test_adapters import java_pilot
from backend.validation.test_adapters.java_pilot import (
    FIXED_TEST,
    POM,
    UPLOADED_POM,
    UPLOADED_SOURCE,
)

gate_api = test_f08_issue_selection.gate_api
real_tools = test_f08_issue_selection.real_tools

_SECOND_SHA256 = "aad7985a1a82321802aa9f83eb784cfb4500c58788fbdaa57951f3359c3f1e7f"
_LINE = b"        int spare = 1;\n"


class FixtureProposal:
    name = "fixture"
    model = "fixed-quality-removal"
    max_parallel = 1

    async def generate(self, prompt, **_limits):
        (source,) = json.loads(prompt)["files"]
        old = [line + "\n" for line in source["lines"]]
        assert old.count(_LINE.decode()) == 1
        new = [line for line in old if line != _LINE.decode()]
        alias = source["alias"]
        patch = "".join(unified_diff(old, new, "a/" + alias, "b/" + alias))
        return Generation(json.dumps({
            "diff": patch, "explanation": "Remove the unused local.",
        }), 100, 50, "fixture-unused-local")


def _store_observed_candidate(store, approved, finding, runtime):
    scope, selection = approved.bundle.scope, approved.selection
    paths = (UPLOADED_SOURCE,)
    identity = canonical_sha256([scope.baseline_sha256, selection.id, finding.id])
    job = Job("job:" + identity, finding.id, identity, (), (), paths, paths, b"{}")
    plan = TaskDAG(
        (job,), ACTOR, scope.analysis_id, selection.id, selection.approval_ref,
        selection.fingerprint, canonical_sha256(scope.model_dump(mode="json")),
        scope.run_id, scope.version_id, scope.baseline_sha256,
    )
    ledger = RetryLedger(store.engine)
    slot = ledger.claim(plan, job, identity)
    assert slot is not None
    proposal = PatchManager(
        approved, FixtureProposal(), Egress("fixture"), cloud_consent=True,
        limits=Limits(), protected_paths=(), reviewed_masks={},
    )
    patch = asyncio.run(proposal.generate(
        job, approved.sources, attempt=slot.attempt,
        mark_dispatch=lambda: ledger.dispatch(plan, slot),
    ))
    assert ledger.stage(plan, slot, patch)
    frozen, characterization = _pilot_inputs()
    pilot = JavaPilot(UPLOADED_SOURCE, UPLOADED_POM, FIXED_TEST, frozen, characterization)
    outcome = CandidateValidator(SandboxWorker(store, runtime, CONSENT_VERSION)).validate(
        actor_id=ACTOR, baseline=approved.bundle, draft=patch, pilot=pilot,
        policy=PatchPolicy(scope, paths, tuple(approved.bundle.files), (frozen.suite,)),
        quality_paths=tuple(sorted((UPLOADED_SOURCE, FIXED_TEST))),
    )
    assert outcome.applicability == "APPLICABLE", (
        outcome.reasons, outcome.validation.quality_reason,
    )
    assert outcome.validation.quality_outcome == "IMPROVED"
    assert outcome.validation.security_status == "CLEAN"
    ledger.complete(plan, slot, outcome.applicability, None, ValidationReceipt(
        bundle=outcome.bundle, payloads=outcome.artifact_payloads,
    ))


def test_real_java_quality_and_security_produce_owner_zip(gate_api, real_tools, monkeypatch):
    client, owner, other = gate_api
    needle = b"        return available;"
    variant = SOURCE_BYTES.replace(needle, _LINE + needle)
    assert sha256(variant).hexdigest() == _SECOND_SHA256
    # Authorize this exact second input only in the acceptance test. Both real
    # assertions and the product's original protected source remain in place.
    monkeypatch.setattr(java_pilot, "SOURCE_SHA256", _SECOND_SHA256)
    monkeypatch.setattr(sandbox_service, "SOURCE_SHA256", _SECOND_SHA256)
    monkeypatch.setenv("GENESIS_SANDBOX_IMAGE_ID", os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"])
    inventory = {
        UPLOADED_SOURCE: variant, UPLOADED_POM: (ROOT / POM).read_bytes(),
        FIXED_TEST: (ROOT / FIXED_TEST).read_bytes(),
    }
    uploaded = client.post(
        "/api/projects", headers={**owner, "Idempotency-Key": "f12-positive-upload"},
        json={
            "kind": "folder", "selected_language": "java",
            "files": [
                {"path": path, "data_base64": b64encode(raw).decode("ascii")}
                for path, raw in inventory.items()
            ],
            "consents": {
                key: {"version": CONSENT_VERSION, "granted": True} for key in CONSENT_KINDS
            },
        },
    )
    assert uploaded.status_code == 201
    store, endpoint, bundle = analyze(
        client, owner, uploaded.json(), real_tools, State.AWAITING_ISSUE_SELECTION,
    )
    (finding,) = [
        row for row in bundle.records
        if row.kind == "Finding" and row.rule_id == "pmd/java/bestpractices/UnusedLocalVariable"
    ]
    selection = client.post(
        endpoint + "/issue-selections",
        headers={**owner, "Idempotency-Key": "f12-positive-gate-1"},
        json=draft(bundle, finding),
    )
    assert selection.status_code == 200
    approved = load_approval(
        store, actor_id=ACTOR, analysis_id=bundle.scope.analysis_id,
        selection_id=selection.json()["data"]["records"][-1]["id"],
    )
    v0 = store.download(ACTOR, bundle.scope.version_id)
    _store_observed_candidate(store, approved, finding, real_tools)

    approval_url = endpoint + "/patch-approval"
    menu = client.get(approval_url, headers=owner)
    assert menu.status_code == 200
    body = menu.json()
    assert len(body["choices"]) == 1
    approved_set = client.post(
        approval_url, headers={**owner, "Idempotency-Key": "f12-positive-gate-2"},
        json={"schema_version": "1.0.0", "scope": body["scope"],
              "snapshot_id": body["snapshot_id"], "selected": body["choices"]},
    )
    assert approved_set.status_code == 200
    receipt = approved_set.json()
    assert receipt["verdict"] == "VALIDATED", receipt.get("reasons")
    checks = receipt["combined_validation"]
    assert (checks["build_status"], checks["behavior_status"], checks["quality_outcome"],
            checks["security_status"]) == ("PASSED", "PASSED", "IMPROVED", "CLEAN")
    download = endpoint + f'/artifacts/{receipt["artifact_id"]}/download'
    assert client.get(download, headers=other).status_code == 404
    first = client.get(download, headers=owner)
    second = client.get(download, headers=owner)
    assert first.status_code == second.status_code == 200
    assert first.content == second.content
    assert receipt["artifact_id"] == f"artifact:{sha256(first.content).hexdigest()}"
    with ZipFile(io.BytesIO(first.content)) as archive:
        assert {path: archive.read(path) for path in archive.namelist()} == {
            **inventory, UPLOADED_SOURCE: SOURCE_BYTES,
        }
    assert store.download(ACTOR, bundle.scope.version_id) == v0

    listing = client.get("/api/analyses/history", headers=owner)
    assert listing.status_code == 200
    assert listing.json()["runs"][0]["run_id"] == bundle.scope.run_id
    report_url = endpoint + "/report"
    assert client.get(report_url, headers=other).status_code == 404
    assert client.get(report_url + ".html", headers=other).status_code == 404
    report = client.get(report_url, headers=owner)
    assert report.status_code == 200
    data = report.json()
    assert data["zip_artifact_id"] == receipt["artifact_id"]
    assert data["run_id"] == bundle.scope.run_id
    assert data["version_id"] == bundle.scope.version_id
    target = next(row for row in data["measurements"]
                  if row["label"] == "Selected rule occurrences")
    assert target["status"] == "COMPARABLE"
    assert (target["before"]["value"], target["after"]["value"]) == (1, 0)
    assert target["percent_change"] == -100
    assert {item["tool"]: item["new_findings"] for item in data["new_quality_findings"]} == {
        "pmd": 0, "cpd": 0,
    }
    page = client.get(report_url + ".html", headers=owner)
    assert page.status_code == 200
    for side in ("before", "after"):
        assert target[side]["id"] in page.text
        assert all(item in page.text for item in target[side]["evidence_ids"])
    assert bundle.scope.run_id in page.text
    assert "int spare" not in report.text and "int spare" not in page.text
    pdf_url = report_url + ".pdf"
    assert client.get(pdf_url, headers=other).status_code == 404
    assert client.post(report_url + "/narrative", headers=other).status_code == 404
    assert client.get("/api/analyses/history", headers=other).json()["runs"] == []

    def fail_render(_):
        raise OSError("Private renderer detail")

    with monkeypatch.context() as failure:
        failure.setattr(reporting_routes, "pdf_report", fail_render)
        failed = client.get(pdf_url, headers=owner)
        assert failed.status_code == 503 and "Private renderer" not in failed.text
        during_failure = client.get(download, headers=owner)
        assert during_failure.status_code == 200 and during_failure.content == first.content

    pdf = client.get(pdf_url, headers=owner)
    assert pdf.status_code == 200
    assert b"Before: 1.0" in pdf.content and b"After: 0.0" in pdf.content
    assert rb"Change \(%\): -100.0" in pdf.content
    assert b"int spare" not in pdf.content
    for side in ("before", "after"):
        assert target[side]["id"].encode() in pdf.content
        assert all(item.encode() in pdf.content for item in target[side]["evidence_ids"])
    assert bundle.scope.run_id.encode() in pdf.content
    assert bundle.scope.version_id.encode() in pdf.content
    assert client.get(report_url, headers=owner).json()["zip_artifact_id"] == receipt["artifact_id"]
    again = client.get(download, headers=owner)
    assert again.status_code == 200 and again.content == first.content
    assert again.headers["ETag"] == first.headers["ETag"]

    async def choose(options):
        return [next(item["choice"] for item in options
                     if item["measurement"] == target["label"])]

    monkeypatch.setattr(app.state, "report_selector", choose, raising=False)
    narration = client.post(report_url + "/narrative", headers=owner)
    assert narration.status_code == 200
    (statement,) = narration.json()["statements"]
    expected_evidence = {identifier for side in ("before", "after")
                         for identifier in target[side]["evidence_ids"]}
    assert set(statement["evidence_ids"]) == expected_evidence
    assert "before 1.0, after 0.0" in statement["text"]

    with state_write(store.engine) as db:
        db.execute(snapshots.update().where(snapshots.c.version_id == bundle.scope.version_id)
                   .values(expires_at="2000-01-01T00:00:00.000000Z"))
    (expired,) = client.get("/api/analyses/history", headers=owner).json()["runs"]
    assert expired["run_id"] == bundle.scope.run_id and not expired["report_available"]
    for url in (report_url, report_url + ".html", pdf_url, download):
        assert client.get(url, headers=owner).status_code == 404
    assert client.post(report_url + "/narrative", headers=owner).status_code == 404
