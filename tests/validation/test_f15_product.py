"""Product upload and approval route with real sandboxes and a synthetic cloud reply."""

import io
import json
import os
from base64 import b64encode
from hashlib import sha256
from zipfile import ZipFile

import pytest
from sqlalchemy import select
from test_f08_issue_selection import ACTOR, CONSENT_VERSION, draft
from test_f08_issue_selection import gate_api as gate_api
from test_f14_mix_sandbox import known_suite, seal
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot

from backend.api.issue_analysis import run_analysis
from backend.api.issue_selection import IssueSelections
from backend.app.main import app
from backend.core.schemas.models import Artifact, Evidence
from backend.core.workflow import State
from backend.refactoring.providers import groq
from backend.refactoring.retry.feedback import Feedback
from backend.refactoring.retry.ledger import _history, _units
from backend.storage.source_snapshots import CONSENT_KINDS
from backend.validation.sandbox import service as sandbox_service
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.test_adapters import java_pilot
from backend.workers.approved_patches import ReviewedInputs


def _log_attempts(language, attempts):
    """Keep prompts, candidate data and evidence identifiers out of test output."""
    known = {"APPLICABLE", "REJECTED", "UNVERIFIED", "TRANSPORT_UNAVAILABLE",
             "READY", "GENERATING", "VALIDATING"}
    for number, stage, feedback in attempts:
        codes = Feedback.model_validate(feedback).for_provider() if feedback else {}
        print(language, number, stage if stage in known else "UNKNOWN", codes)


def reviewed_fixture(bundle, target, name, mode=None):
    symbol, = [r for r in bundle.records if r.kind == "Symbol" and r.name == name]
    symbols = [symbol.id]
    if mode == "atomic":
        second, = [r for r in bundle.records if r.kind == "Symbol" and r.name == "positive"]
        symbols.append(second.id)
    artifact = Artifact(
        id="artifact:fixture-review", sha256=sha256(b"synthetic").hexdigest(),
        media_type="application/json", redaction="NO_SENSITIVE_CONTENT",
    )
    proof = Evidence(
        schema_version="1.0.0", scope=bundle.scope,
        subject_sha256=bundle.scope.baseline_sha256, recorded_at=target.recorded_at,
        id="evidence:fixture-review", kind="Evidence", producer_kind="HUMAN",
        actor_id="actor:synthetic-review", tool=target.tool, rule_id=None, model=None,
        artifact_id=artifact.id, location_ids=target.location_ids if mode == "expression" else [],
        symbol_ids=symbols,
        verification="VERIFIED", confidence=target.confidence, redaction=artifact.redaction,
    )
    return ReviewedInputs(
        catalog=bundle.model_copy(update={
            "artifacts": [*bundle.artifacts, artifact], "records": [*bundle.records, proof],
        }), effects={target.id: proof.id}, masks={},
    )


@pytest.mark.parametrize(("root", "language", "relative"), [
    ("", "java", java_pilot.UPLOADED_SOURCE),
    ("go", "go", "normalize.go"),
    ("dotnet", "csharp", "src/Calculator.cs"),
    ("cpp", "cpp", "src/normalize.cpp"),
    ("service", "python", "score.py"),
    ("client", "javascript", "src/score.js"),
    ("web", "typescript", "src/score.ts"),
])
def test_product_path(gate_api, mixed_snapshot, tmp_path, monkeypatch, root, language, relative):
    exercise(gate_api, mixed_snapshot, tmp_path, monkeypatch, root, language, relative)


def exercise(gate_api, mixed_snapshot, tmp_path, monkeypatch, root, language, relative, *,
             live=False, review_hook=None, tool=False, mode=None, pair=False):
    if live != "ollama":
        monkeypatch.delenv("GENESIS_OLLAMA_CLOUD_MODEL", raising=False)
    client, owner, other = gate_api
    image = os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"]
    monkeypatch.setenv("GENESIS_SANDBOX_IMAGE_ID", image)
    files = {p: raw for p, raw in mixed_snapshot[2].items() if p.startswith(root + "/")}
    name, replacement = "normalize", ""
    source = root + "/" + relative
    if language == "java":
        # Isolate a second, explicitly pinned test input, as in F12 live ZIP.
        # Production still requires the original characterization source.
        source = relative
        files = {p: mixed_snapshot[2][p] for p in (
            source, java_pilot.UPLOADED_POM, java_pilot.FIXED_TEST,
        )}
        files[source] = files[source].replace(
            b"int remaining = available - quantity;",
            b"int remaining = remainder(available, quantity);",
        ).replace(
            b"    public record",
            b"    private static int remainder(int available, int quantity) {\n"
            b"        int balance = available - quantity;\n        return available - quantity;\n"
            b"    }\n\n    public record",
        )
        digest = "232a2fe8e08dae19aa4bb2c68b94d56f4143db2e36f73c431da832093c6bb1e2"
        assert sha256(files[source]).hexdigest() == digest
        monkeypatch.setattr(java_pilot, "SOURCE_SHA256", digest)
        monkeypatch.setattr(sandbox_service, "SOURCE_SHA256", digest)
        name = "remainder"
        marker, replacement = "return available - quantity;", "return balance;"
        rule = "pmd/java/bestpractices/UnusedLocalVariable"
    elif language == "go":
        name = "Normalize"
        rule = "go-redundant-bool-comparison"
        marker, replacement = "nonnegative == false", "!nonnegative"
    elif language == "cpp":
        rule = "readability-simplify-boolean-expr"
        marker, replacement = "enabled == true", "enabled"
    elif language == "csharp":
        name, rule = "Clamp", "CS0219"
        marker, replacement = "? 0", "? unused - 1"
    elif mode == "expression":
        files[source] = (
            b"ENABLED = True == True\n\n"
            b"def normalize(value):\n    return max(value, 0) if ENABLED else value\n"
        )
        rule, marker, replacement = "E712", "True == True", "True"
    elif mode == "atomic":
        files[source] = (
            b"# outside-the-job\n"
            b"def positive(value):\n    return (value > 0) == True\n\n"
            b"def normalize(value):\n    return value if positive(value) == True else 0\n"
        )
        rule, marker = "E712", " == True"
        # Ruff emits two separate observations. Simulate one multi-location
        # finding at the analyzer boundary, before selection and fingerprinting.
        from backend.api import issue_analysis

        gate_bundle = issue_analysis._gate_bundle

        def grouped(*args):
            bundle = gate_bundle(*args)
            a, b = [r for r in bundle.records if r.kind == "Finding" and r.rule_id == rule]
            assert a.tool == b.tool and a.evidence_ids == b.evidence_ids
            combined = a.model_copy(update={"location_ids": a.location_ids + b.location_ids})
            return bundle.model_copy(update={
                "records": [combined if r == a else r for r in bundle.records if r != b],
            })

        monkeypatch.setattr(issue_analysis, "_gate_bundle", grouped)
    elif tool:
        files[source] = b"import math\n" + files[source]
        rule, marker = "F401", "import math\n"
    elif language == "python":
        files[source] = files[source].replace(
            b"max(value, 0)", b"value if (value >= 0) == True else 0",
        )
        rule, marker = "E712", " == True"
    else:
        files[source] = files[source].replace(b"  return", b"  debugger;\n  return")
        rule, marker = "no-debugger", "  debugger;"
    if pair:
        assert live == "local" and language == "python"
        files["service/extra.py"] = b"def nonzero(value):\n    return (value != 0) == True\n"
    if review_hook:
        assert language == "python"
        files[source] = files[source].replace(
            b"    return", b"    # private-fixture-marker\n    return",
        )
    frozen = seal(files, *known_suite(root)).manifest if root else None
    upload = client.post(
        "/api/projects", headers={**owner, "Idempotency-Key": "f15-web-upload"},
        json={
            "kind": "folder", "selected_language": language,
            "files": [{"path": k, "data_base64": b64encode(v).decode()} for k, v in files.items()],
            "consents": {k: {"version": CONSENT_VERSION, "granted": True} for k in CONSENT_KINDS},
        },
    )
    assert upload.status_code == 201
    version = upload.json()["version_id"]
    store = app.state.input_service.snapshots
    original = store.download(ACTOR, version)
    analysis, state = run_analysis(
        store, ACTOR, version, DockerSandbox(image), CONSENT_VERSION,
        component_seal=frozen,
    )
    assert state == State.AWAITING_ISSUE_SELECTION
    endpoint = "/api/analyses/" + analysis
    bundle, passing = IssueSelections(store).findings(ACTOR, analysis)
    if review_hook:
        assert b"private-fixture-marker" in files[source]
        review_hook(store, analysis, bundle, source)
    findings = [r for r in bundle.records if r.kind == "Finding" and r.rule_id == rule]
    count = 2 if pair else 1
    assert len(findings) == count
    selection = draft(bundle, findings[0], test_ids=passing)
    if pair:
        from f15_local_generation import review_pair

        reviewed = review_pair(bundle, findings, selection)
    else:
        reviewed = reviewed_fixture(bundle, findings[0], name, mode)
    review = tmp_path / "review.json"
    review.write_text(reviewed.model_dump_json())
    monkeypatch.setenv("GENESIS_PATCH_REVIEW", str(review))
    if live == "ollama":
        assert os.environ.get("GENESIS_OLLAMA_CLOUD_MODEL")
        assert os.environ.get("GENESIS_OLLAMA_ZERO_EXTRA_COST") == "1"
    elif live == "local":
        from f15_local_generation import LocalQwen

        from backend.workers import approved_patches

        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        monkeypatch.setattr(approved_patches, "Groq", LocalQwen)
    elif tool:
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        monkeypatch.delenv("GENESIS_GROQ_FREE_PLAN", raising=False)
    elif live:
        if not os.environ.get("GROQ_API_KEY") or os.environ.get("GENESIS_GROQ_FREE_PLAN") != "1":
            pytest.fail("Live smoke requires an operator-confirmed free account.")
    else:
        monkeypatch.setenv("GENESIS_GROQ_FREE_PLAN", "1")
        monkeypatch.setenv("GROQ_API_KEY", "synthetic")
    calls = []

    def respond(body, _key):
        request = json.loads(json.loads(body)["messages"][1]["content"])
        unit = request["unit"]
        calls.append(unit)
        assert name in unit
        assert marker in unit
        candidate = unit.replace(marker, replacement)
        if len(calls) == 1:
            old, broken = {
                "java": ("return balance;", "return -balance;"),
                "python": ("else 0", "else -1"),
                "javascript": ("Math.max(0, value)", "value"),
                "typescript": ("Math.max(0, value)", "value"),
                "go": ("return 0", "return -1"),
                "csharp": ("? unused - 1", "? unused"),
                "cpp": ("return enabled", "return false"),
            }[language]
            assert old in candidate
            candidate = candidate.replace(old, broken)
        else:
            assert unit == calls[0]
            assert request["correction"]["behavior"] == "FAILED"
            assert "REGRESSION" in request["correction"]["reasons"]
            assert "evidence_ids" not in request["correction"]
        return json.dumps({
            "id": "synthetic", "model": groq.Groq.model,
            "usage": {"prompt_tokens": 500, "completion_tokens": 50},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "replacement": candidate,
                "explanation": "Remove redundant code.",
            })}}],
        }).encode()

    if mode:
        from backend.refactoring.providers import ollama_cloud

        def synthetic(body):
            envelope = json.loads(body)
            prompt = envelope["messages"][1]["content"]
            request = json.loads(prompt)
            assert "outside-the-job" not in prompt and "score.py" not in prompt
            calls.append(request)
            reply = {"explanation": "Remove redundant comparisons."}
            if mode == "atomic":
                assert len(request["units"]) == len(request["context"]) == 2
                assert all(unit.count("def ") == 1 for unit in request["units"])
                fixed = [unit.replace(marker, replacement) for unit in request["units"]]
                if len(calls) == 1:
                    fixed = [unit.replace("else 0", "else -1") for unit in fixed]
                reply["replacements"] = fixed
            else:
                assert request["expression"] == marker
                assert set(request) <= {"expression", "rules", "correction"}
                assert "ENABLED" not in prompt and "normalize" not in prompt
                reply["replacement"] = "False" if len(calls) == 1 else replacement
            if len(calls) == 2:
                assert request["correction"]["behavior"] == "FAILED"
            return json.dumps({
                "model": envelope["model"], "done": True, "done_reason": "stop",
                "prompt_eval_count": 1200, "eval_count": 60,
                "message": {"role": "assistant", "content": json.dumps(reply)},
            }).encode()

        monkeypatch.setattr(ollama_cloud, "_post", synthetic)
        monkeypatch.setenv("GENESIS_OLLAMA_CLOUD_MODEL", ollama_cloud.MODELS[0])
        monkeypatch.setenv("GENESIS_OLLAMA_ZERO_EXTRA_COST", "1")
    elif not live:
        monkeypatch.setattr(groq, "_post", respond)
    gate = client.post(
        endpoint + "/issue-selections", headers={**owner, "Idempotency-Key": "f15-web-first"},
        json=selection,
    )
    assert gate.status_code == 200
    with store.engine.begin() as db:
        units = db.execute(select(_units.c.blocked)).all()
        attempts = db.execute(
            select(_history.c.number, _history.c.stage, _history.c.feedback)
            .order_by(_history.c.number)
        ).all()
    stages = [(row.stage,) for row in attempts]
    _log_attempts(language, attempts)
    menu = client.get(endpoint + "/patch-approval", headers=owner)
    assert menu.status_code == 200
    outcomes = endpoint + "/unit-outcomes"
    pending = client.get(outcomes, headers=owner).json()
    assert pending["denominator"] == pending["kept_at_v0"] == pending["still_open"] == count
    assert pending["solved"] == pending["rejected"] == 0
    assert units == [(False,)] * count
    if tool:
        from backend.refactoring.retry.ledger import DraftReceipt, _payloads

        assert not calls and stages == [("APPLICABLE",)]
        with store.engine.begin() as db:
            raw = db.execute(select(_payloads.c.draft)).scalar_one()
        entry = DraftReceipt.model_validate_json(raw)
        assert entry.proposal.origin.kind == "TOOL" and entry.proposal.origin.rule == "F401"
        assert entry.candidate.model is None and entry.prompt_tokens == entry.completion_tokens == 0
    elif live:
        assert count <= len(stages) <= 3 * count
        assert stages.count(("APPLICABLE",)) == count and stages[-1] == ("APPLICABLE",)
    else:
        assert len(calls) == 2, (units, stages)
        assert stages == [("REJECTED",), ("APPLICABLE",)]
    choices = menu.json()["choices"]
    assert len(choices) == count
    receipt = client.post(
        endpoint + "/patch-approval", headers={**owner, "Idempotency-Key": "f15-web-second"},
        json={"schema_version": "1.0.0", "scope": menu.json()["scope"],
              "snapshot_id": menu.json()["snapshot_id"], "selected": choices},
    )
    assert receipt.status_code == 200
    result = receipt.json()
    assert result["verdict"] == "VALIDATED", result.get("reasons")
    assert client.get(outcomes, headers=other).status_code == 404
    completed = client.get(outcomes, headers=owner).json()
    assert completed["denominator"] == completed["solved"] == count
    assert completed["kept_at_v0"] == completed["still_open"] == completed["rejected"] == 0
    download = endpoint + "/artifacts/" + result["artifact_id"] + "/download"
    assert client.get(download, headers=other).status_code == 404
    archive = client.get(download, headers=owner)
    assert result["artifact_id"] == "artifact:" + sha256(archive.content).hexdigest()
    with ZipFile(io.BytesIO(archive.content)) as zipfile:
        contents = {p: zipfile.read(p) for p in zipfile.namelist()}
        assert contents.keys() == files.keys()
        changed = {p for p in contents if contents[p] != files[p]}
        assert changed == ({source, "service/extra.py"} if pair else {source})
        if not live:
            assert contents[source] == files[source].replace(marker.encode(), replacement.encode())
    if live == "ollama":
        print(json.dumps({"language": language, "model": os.environ["GENESIS_OLLAMA_CLOUD_MODEL"],
                          "attempts": [s[0] for s in stages], "zip": result["artifact_id"],
                          "verdict": result["verdict"], "source": bundle.scope.baseline_sha256}))
    assert store.download(ACTOR, version) == original
    report = endpoint + "/report"
    result_report = client.get(report, headers=owner).json()
    assert result_report["zip_artifact_id"] == result["artifact_id"]
    assert result_report["unit_outcomes"] == {
        key: completed[key] for key in result_report["unit_outcomes"]
    }
    html = client.get(report + ".html", headers=owner).text
    pdf = client.get(report + ".pdf", headers=owner).content
    for label in (bundle.scope.run_id, "Unit outcomes", "Still open", "Unit decisions"):
        assert label in html and label.encode() in pdf
    assert client.get("/api/analyses/history", headers=owner).json()["runs"][0]["run_id"] == (
        bundle.scope.run_id
    )

    if live == "local":
        print("LOCAL_RESULT", json.dumps({
            "language": language, "jobs": count, "attempts": [s[0] for s in stages],
            "zip": result["artifact_id"], "verdict": result["verdict"],
            "source": bundle.scope.baseline_sha256, "run": bundle.scope.run_id,
        }))
