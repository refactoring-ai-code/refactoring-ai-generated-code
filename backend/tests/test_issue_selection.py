"""Exercise Gate 1 HTTP authentication and contract handling without a tool runtime."""

import json
import secrets
from hashlib import sha256

import pytest
from backend.app.main import app
from backend.core.schemas.models import ErrorEnvelope
from backend.storage.source_snapshots import CONSENT_KINDS
from fastapi.testclient import TestClient

ORIGIN = "https://testserver"
CONSENT_VERSION = "test-v1"
ACTOR = "actor:gate-owner"


@pytest.fixture
def gate_api(tmp_path, monkeypatch):
    actors = {ACTOR: secrets.token_hex(32), "actor:other": secrets.token_hex(32)}
    headers = {actor: {"Authorization": f"Bearer {token}"} for actor, token in actors.items()}
    monkeypatch.setenv("GENESIS_DATABASE_PATH", str(tmp_path / "gate.sqlite"))
    monkeypatch.setenv(
        "GENESIS_INPUT_ACTOR_DIGESTS",
        json.dumps(
            {actor: sha256(token.encode("ascii")).hexdigest() for actor, token in actors.items()}
        ),
    )
    monkeypatch.setenv(
        "GENESIS_INPUT_POLICY",
        json.dumps(
            {
                "versions": dict.fromkeys(CONSENT_KINDS, CONSENT_VERSION),
                "retention_days": 1,
            }
        ),
    )
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, headers[ACTOR], headers["actor:other"]


def browser_session(client, operator):
    response = client.post("/api/security/session-grants", headers=operator)
    assert response.status_code == 200
    grant = response.json()["grant"]
    response = client.post(
        "/api/security/session",
        json={"grant": grant},
        headers={"Origin": ORIGIN},
    )
    assert response.status_code == 204
    cookies = response.headers.get_list("set-cookie")
    assert any("HttpOnly" in cookie and "Path=/api/analyses/" in cookie for cookie in cookies)
    assert any("HttpOnly" in cookie and "Path=/api/versions/" in cookie for cookie in cookies)


def test_gate_browser_reads_require_the_explorer_header_and_auth(gate_api):
    client, owner, _ = gate_api
    url = "/api/analyses/analysis:missing/findings"
    response = client.get(url, headers={"X-Genesis-Explorer": "1"})
    assert response.status_code == 401
    ErrorEnvelope.model_validate(response.json())
    browser_session(client, owner)
    assert client.get(url).status_code == 403
    assert (
        client.get(
            url,
            headers={
                "X-Genesis-Explorer": "1",
                "Origin": "https://other.example",
            },
        ).status_code
        == 403
    )
    response = client.get(url, headers={"X-Genesis-Explorer": "1"})
    assert response.status_code == 404
    ErrorEnvelope.model_validate(response.json())


def test_gate_rejects_duplicate_json_keys_invalid_keys_and_cross_origin(gate_api):
    client, owner, _ = gate_api
    url = "/api/analyses/analysis:missing/issue-selections"
    browser_session(client, owner)
    assert client.post(url, headers={"Origin": "https://other.example"}, json={}).status_code == 403
    headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
    assert client.post(url, headers=headers, json={}).status_code == 422
    headers["Idempotency-Key"] = "gate-test"
    response = client.post(url, headers=headers, content=b'{"scope":{},"scope":{}}')
    assert response.status_code == 422
    assert ErrorEnvelope.model_validate(response.json()).code == "INVALID_CONTRACT"
