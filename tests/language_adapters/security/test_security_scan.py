"""Actual tool and authenticated product-path evidence for F07A-SCAN."""

from __future__ import annotations

import base64
import logging
import os
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest
import rfc8785
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select

from backend.analyzers.security import scanners, sessions
from backend.analyzers.security.pipeline import MASK, normalize, scan_version
from backend.analyzers.security.scanners import scan_tool
from backend.analyzers.security.snapshot import InvalidSnapshot, git_tree_id, verify_sources
from backend.app.main import app
from backend.core.schemas.models import Finding
from backend.storage.state_schema import jobs

SYNTHETIC = "GENESIS_FAKE_SECRET_" + "12345678"
SOURCE = (f'pré = "{SYNTHETIC}"\r\nlabel = "💡"; value = eval(input_value)\r\n').encode()
LOCK = b"""version = 3

[[package]]
name = "time"
version = "0.1.44"
source = "registry+https://github.com/rust-lang/crates.io-index"
"""
ORIGIN = "https://genesis.test"
TOKEN = "a" * 64
OTHER = "b" * 64
OWNER_HEADERS = {"Authorization": f"Bearer {TOKEN}"}
INTAKE = {
    "kind": "folder",
    "files": [
        {"path": f"sample_{SYNTHETIC}.py", "data_base64": base64.b64encode(SOURCE).decode()},
        {"path": "Cargo.lock", "data_base64": base64.b64encode(LOCK).decode()},
    ],
    "consents": {
        name: {"version": "test-v1", "granted": name in {"terms", "retention"}}
        for name in ("terms", "retention", "cloud_transmission", "dynamic_execution")
    },
}


@pytest.fixture
def cache() -> Path:
    path = Path(os.environ["GENESIS_SCANNER_SMOKE_DB"])
    assert (path / "osv-scalibr" / "crates.io" / "all.zip").is_file()
    return path


def test_gitleaks_real_report_is_redacted_before_storage(tmp_path):
    receipt = scan_tool("gitleaks", tmp_path, {"sample.py": SOURCE}, None)
    assert receipt.status == "COMPLETED", receipt.reason
    assert {item.rule for item in receipt.observations} >= {"genesis-synthetic-secret"}
    payload = (tmp_path / "gitleaks" / "redacted-gitleaks.json").read_bytes()
    assert SYNTHETIC.encode() not in payload
    assert receipt.version == "8.30.1"
    assert receipt.config_sha256


def test_semgrep_real_report_resolves_unicode_crlf(tmp_path):
    sources = {"source/é.py": SOURCE}
    receipt = scan_tool("semgrep", tmp_path, sources, None)
    assert receipt.status == "COMPLETED", receipt.reason
    assert len(receipt.observations) == 1
    description = {
        "project_id": "project:fixture", "version_id": "version:fixture",
        "manifest_sha256": "f" * 64, "manifest": {"excluded": []},
    }
    result = normalize(description, sources, [receipt])
    scope = result.bundle.scope
    assert normalize(description, sources, [receipt], approved_scope=scope).bundle.scope == scope
    with pytest.raises(InvalidSnapshot):
        normalize(description, {"changed.py": SOURCE}, [receipt], approved_scope=scope)
    location = next(row for row in result.bundle.records if row.kind == "SourceLocation")
    assert location.resolution == "RESOLVED"
    assert (location.start_line, location.start_column) == (2, 22)
    assert receipt.version == "1.187.0"


def test_osv_scanner_real_offline_advisory_and_unavailable_data(tmp_path, cache):
    sources = {"dependencies/Cargo.lock": LOCK}
    receipt = scan_tool("osv-scanner", tmp_path, sources, cache)
    assert receipt.status == "COMPLETED", receipt.reason
    assert "RUSTSEC-2020-0071" in {finding.rule for finding in receipt.observations}
    assert receipt.version == "2.7.1"
    assert receipt.config_sha256
    missing = tmp_path / "unavailable"
    missing.mkdir()
    unavailable = scan_tool("osv-scanner", missing, sources, missing)
    assert unavailable.status == "INCOMPLETE"
    assert not unavailable.observations


def test_browser_grant_and_session_are_separate_and_expire(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(sessions, "monotonic", lambda: now[0])
    browser = sessions.BrowserSessions()
    stale_grant = browser.grant("actor:owner")
    now[0] += sessions.GRANT_SECONDS
    assert browser.exchange(stale_grant) is None
    grant = browser.grant("actor:owner")
    assert browser.actor(grant) is None
    session = browser.exchange(grant)
    assert session != grant
    assert browser.actor(session) == "actor:owner"
    assert browser.exchange(grant) is None
    now[0] += sessions.SESSION_SECONDS
    assert browser.actor(session) is None


def test_missing_scanner_or_untrusted_output_cannot_claim_clean(tmp_path, monkeypatch):
    monkeypatch.setattr(scanners.shutil, "which", lambda _tool: None)
    source = {"example.py": SOURCE}
    missing = scan_tool("gitleaks", tmp_path, source, None)
    assert missing.status == "UNAVAILABLE"
    monkeypatch.setattr(scanners.shutil, "which", lambda _tool: "/trusted/semgrep")
    results = iter([
        (0, b"1.187.0"),
        (0, b'{"paths":{"scanned":[]}, "results":[], "errors":[]}'),
    ])
    monkeypatch.setattr(scanners, "process", lambda *_args, **_kwargs: next(results))
    unreviewed = scan_tool("semgrep", tmp_path, source, None)
    assert unreviewed.status == "INCOMPLETE"
    assert not unreviewed.observations


def test_snapshot_tree_matches_git_and_rejects_linked_paths(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    git = ["git", "-C", str(tmp_path), "-c", "core.autocrlf=false"]
    subprocess.run(
        [*git, "init", "--quiet", "--object-format=sha1"],
        env=env, check=True, capture_output=True,
    )
    sources = {"alpha": b"x", "source/é.py": SOURCE, "source.py": b"plain\n"}
    for name, payload in sources.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    subprocess.run([*git, "add", "-f", "--", *sources], env=env, check=True, capture_output=True)
    actual = subprocess.check_output([*git, "write-tree"], env=env, text=True).strip()
    assert git_tree_id(sources) == actual
    manifest = {"files": [
        {"path": key, "size": len(value), "sha256": sha256(value).hexdigest()}
        for key, value in sources.items()
    ]}
    digest = sha256(rfc8785.dumps(manifest)).hexdigest()
    assert verify_sources(tmp_path, manifest, digest) == sources
    (tmp_path / "source").rename(tmp_path / "alias")
    (tmp_path / "source").symlink_to(tmp_path / "alias", target_is_directory=True)
    with pytest.raises(InvalidSnapshot):
        verify_sources(tmp_path, manifest, digest)
    unsafe = {"files": [{"path": "../outside", "size": 0, "sha256": sha256(b"").hexdigest()}]}
    with pytest.raises(InvalidSnapshot):
        verify_sources(tmp_path, unsafe, sha256(rfc8785.dumps(unsafe)).hexdigest())


@pytest.fixture
async def intake_api(tmp_path, monkeypatch, cache):
    import json
    monkeypatch.setenv("GENESIS_DATABASE_PATH", str(tmp_path / "private" / "database.sqlite"))
    monkeypatch.setenv("GENESIS_INPUT_ACTOR_DIGESTS", json.dumps({
        "actor:owner": sha256(TOKEN.encode()).hexdigest(),
        "actor:other": sha256(OTHER.encode()).hexdigest(),
    }))
    monkeypatch.setenv("GENESIS_INPUT_POLICY", json.dumps({
        "retention_days": 1, "versions": dict.fromkeys(INTAKE["consents"], "test-v1"),
    }))
    monkeypatch.setenv("GENESIS_OSV_CACHE", str(cache))
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client:
            yield client


async def test_real_owner_scan_masks_api_prompt_log_and_pdf_and_cannot_enqueue(
    intake_api, caplog,
):
    response = await intake_api.post(
        "/api/projects", headers={**OWNER_HEADERS, "Idempotency-Key": "scan-upload"}, json=INTAKE,
    )
    assert response.status_code == 201, response.text
    source = response.json()
    path = f"/api/versions/{source['version_id']}/security-scan"
    grant = (await intake_api.post("/api/security/session-grants", headers=OWNER_HEADERS)).json()
    assert (await intake_api.post(
        "/api/security/session", headers={"Origin": "https://elsewhere.test"},
        json={"grant": grant["grant"]},
    )).status_code == 403
    cookies = await intake_api.post(
        "/api/security/session", headers={"Origin": ORIGIN}, json={"grant": grant["grant"]},
    )
    assert cookies.status_code == 204
    cookie = cookies.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie
    assert TOKEN not in cookie and grant["grant"] not in cookie
    assert (await intake_api.post(
        "/api/security/session", headers={"Origin": ORIGIN}, json={"grant": grant["grant"]},
    )).status_code == 401
    foreign = await intake_api.post(path, headers={"Origin": "https://elsewhere.test"})
    assert foreign.status_code == 403
    assert (await intake_api.post(
        path, headers={"Authorization": f"Bearer {OTHER}"},
    )).status_code == 404
    with caplog.at_level(logging.INFO, logger="backend.analyzers.security.pipeline"):
        scan = await intake_api.post(path, headers={"Origin": ORIGIN})
    assert scan.status_code == 200, scan.text
    assert scan.headers["cache-control"] == "no-store"
    data = scan.json()
    assert data["scope"]["baseline_sha256"] == source["manifest_sha256"]
    assert SYNTHETIC not in scan.text
    assert MASK in data["prompt"] and "genesis-synthetic-secret" in data["prompt"]
    assert MASK in caplog.text and SYNTHETIC not in caplog.text
    pdf = base64.b64decode(data["report_pdf"], validate=True)
    assert pdf.startswith(b"%PDF-1.4") and MASK.encode() in pdf
    assert SYNTHETIC.encode() not in pdf
    assert "RUSTSEC-2020-0071" in {item["rule_id"] for item in data["findings"]}
    assert all(item["eligibility"] == "INELIGIBLE" for item in data["findings"])

    service = app.state.input_service
    audited = scan_version(service.snapshots, "actor:owner", source["version_id"])
    finding = next(row for row in audited.bundle.records if isinstance(row, Finding))
    with pytest.raises(ValidationError):
        Finding.model_validate({**finding.model_dump(), "eligibility": "ELIGIBLE"})
    with service.snapshots.engine.connect() as db:
        assert db.scalar(select(func.count()).select_from(jobs)) == 0
    manifest = await intake_api.get(
        f"/api/versions/{source['version_id']}/source", headers=OWNER_HEADERS,
    )
    assert manifest.json()["manifest_sha256"] == source["manifest_sha256"]
