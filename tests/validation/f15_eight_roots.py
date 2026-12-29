"""Explicit, offline eight-root acceptance probe requiring the separate edge image."""

import io
import json
import os
import re
import subprocess
import tarfile
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from test_f08_issue_selection import ACTOR, CONSENT_VERSION
from test_f08_issue_selection import gate_api as gate_api
from test_f14_mix_sandbox import known_suite, seal
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot

from backend.api.issue_analysis import _pilot_inputs, snapshot_scope
from backend.app.main import app
from backend.core.schemas.validation import canonical_sha256
from backend.storage.source_snapshots import CONSENT_KINDS, SnapshotCorrupt
from backend.validation.finalize.mixed import Boundary, ReactSeal, _digest
from backend.validation.finalize.mixed_delivery import BoundaryResult, MixedDelivery
from backend.validation.sandbox.docker import DockerSandbox
from backend.validation.sandbox.service import SandboxWorker

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "tests/e2e/f15-p0/boundaries"
UI = ROOT / "frontend/tests/mixed"
EDGES = tuple(
    sorted(
        (
            Boundary("ui", "service", "GET /api/score response schema"),
            Boundary("dotnet", "go", "HTTP response schema"),
            Boundary("go", "cpp", "native ABI"),
        )
    )
)
CASES = (
    "Go/C++ bool semantics via C ABI",
    "Go/C++ unresolved symbol rejected",
    ".NET/Go HTTP positive, missing input, wrong type",
    "React/Python HTTP",
    "negative control exposes incorrect original rendering",
    "React candidate rejects invalid payload",
)


class PinnedProfile:
    """Trusted repository fixture only. Never execute bytes from the request."""

    def __init__(self, originals):
        self.originals = dict(originals)
        self.image = os.environ["GENESIS_BOUNDARY_IMAGE_ID"]
        assert re.fullmatch("sha256:[0-9a-f]{64}", self.image)
        self.suites = {
            root: seal(originals, *known_suite(root))
            for root in ("service", "web", "client", "dotnet", "go", "cpp")
        }
        self.suites[""] = _pilot_inputs()[0]
        self.candidate = (UI / "Score.tsx").read_bytes()
        self.files = {p.name: p.read_bytes() for p in HARNESS.iterdir() if p.is_file()}
        self.files["Candidate.tsx"] = self.candidate
        self.files["Score.tsx"] = originals["ui/Score.tsx"]
        self.files["score.py"] = originals["service/score.py"]
        self.files["normalize.go"] = originals["go/normalize.go"]
        self.files["Calculator.cs"] = originals["dotnet/src/Calculator.cs"]
        for path in ("cpp/src/normalize.cpp", "cpp/src/scale.cpp", "cpp/include/normalize.hpp"):
            self.files[Path(path).name] = originals[path]
        self.lock = (ROOT / "frontend/package-lock.json").read_bytes()

    def resolve(self, files):
        if files != self.originals:
            raise SnapshotCorrupt("Outside registered fixture.")
        suite = ReactSeal(
            _digest(files),
            _digest({**files, "ui/Score.tsx": self.candidate}),
            canonical_sha256([self.image, _digest(self.files), sha256(self.lock).hexdigest()]),
            CASES,
        )
        return {**self.suites, "ui": suite}, EDGES, self.candidate

    def measure(self, plan, before, after):
        assert before == self.originals and after == {**before, "ui/Score.tsx": self.candidate}
        assert plan.edges == EDGES
        assert (
            next(c.suite for c in plan.components if c.root == "ui")
            == self.resolve(before)[0]["ui"]
        )
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode="w") as tar:
            for name, data in self.files.items():
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
        script = """
set -euo pipefail
export GENESIS_BOUNDARY_TMP="$(mktemp -d)"
cd "$GENESIS_BOUNDARY_TMP"
export HOME="$PWD/home" DOTNET_CLI_HOME="$PWD/home" GOCACHE="$PWD/gocache"
export CC=clang-19 CXX=clang++-19 CGO_ENABLED=1
mkdir "$HOME"
tar xf -
ln -s /opt/node_modules node_modules
node -e "if(require('react').version !== '19.3.1') process.exit(1)"
GENESIS_STAGED_FIXTURE=1 bash check.sh
"""
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--pull=never",
                "-i",
                "--network",
                "none",
                "--user",
                "10001:10001",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--read-only",
                "--pids-limit",
                "256",
                "--memory",
                "2g",
                "--cpus",
                "2",
                "--tmpfs",
                "/tmp:rw,exec,nosuid,size=1g",
                "--entrypoint",
                "bash",
                self.image,
                "-ec",
                script,
            ],
            input=payload.getvalue(),
            capture_output=True,
            timeout=150,
            check=False,
        )
        if result.returncode:
            raise SnapshotCorrupt("Boundary runner failed: " + str(result.returncode))
        lines = result.stdout.decode().splitlines()
        observed = [line[5:] for line in lines if line.startswith("PASS ")]
        if sorted(observed) != sorted([*CASES, "React/Python HTTP"]):
            raise SnapshotCorrupt("Incomplete boundary checks.")
        digest = canonical_sha256([plan.digest, _digest(after), self.image, observed])
        return BoundaryResult(_digest(after), plan.digest, CASES, plan.edges, digest)


def test_eight_root_delivery(gate_api, mixed_snapshot, monkeypatch):
    client, owner, other = gate_api
    raw = mixed_snapshot[2]
    response = client.post(
        "/api/projects",
        headers={**owner, "Idempotency-Key": "mixed-eight"},
        json={
            "kind": "folder",
            "selected_language": "java",
            "files": [{"path": p, "data_base64": b64encode(v).decode()} for p, v in raw.items()],
            "consents": {
                k: {"version": CONSENT_VERSION, "granted": k != "cloud_transmission"}
                for k in CONSENT_KINDS
            },
        },
    )
    assert response.status_code == 201
    store = app.state.input_service.snapshots
    version = response.json()["version_id"]
    original = store.download(ACTOR, version)
    scope = snapshot_scope(store.describe(ACTOR, version), raw)
    profile = PinnedProfile(raw)
    worker = SandboxWorker(
        store, DockerSandbox(os.environ["GENESIS_TEST_SANDBOX_IMAGE_ID"]), CONSENT_VERSION
    )
    delivery = MixedDelivery(worker, profile)
    monkeypatch.setattr(app.state, "mixed_delivery", delivery, raising=False)
    url = "/api/mixed/" + scope.analysis_id + "/"
    assert client.get(url + "zip", headers=owner).status_code == 404
    menu = delivery.prepare(ACTOR, scope)
    inventory = menu["inventory"]
    first = {**owner, "Idempotency-Key": "eight-first"}
    second = {**owner, "Idempotency-Key": "eight-second"}

    def post(stage, headers, **params):
        return client.post(url + stage, headers=headers, params={"inventory": inventory, **params})

    assert post("approve", second, subject=_digest(raw)).status_code == 409
    assert post("select", {**other, "Idempotency-Key": "wrong-owner"}).status_code == 404
    one = post("select", first)
    assert one.status_code == 200, one.text
    subject = one.json()["subject"]
    assert post("select", first).json() == one.json()
    assert client.get(url + "zip", headers=owner).status_code == 404
    old = profile.lock
    profile.lock += b" "
    assert post("approve", second, subject=subject).status_code == 409
    profile.lock = old
    assert post("approve", second, subject="f" * 64).status_code == 409
    assert client.get(url + "zip", headers=owner).status_code == 404
    # Reconstruct the service so no in-memory selection can substitute for Gate 1.
    app.state.mixed_delivery = MixedDelivery(worker, PinnedProfile(raw))
    two = post("approve", second, subject=subject)
    assert two.status_code == 200, two.text
    assert post("approve", second, subject=subject).json() == two.json()
    assert (
        post("approve", {**second, "Idempotency-Key": "replay"}, subject=subject).status_code == 409
    )
    for name in ("menu", "zip", "report", "html", "pdf"):
        assert client.get(url + name, headers=other).status_code == 404
    assert client.get("/api/mixed/history", headers=other).json() == {"runs": []}
    report = client.get(url + "report", headers=owner).json()
    assert client.get("/api/mixed/history", headers=owner).json()["runs"] == [report]
    archive = client.get(url + "zip", headers=owner).content
    assert report["zip_artifact_id"] == "artifact:" + sha256(archive).hexdigest()
    with ZipFile(io.BytesIO(archive)) as z:
        assert z.namelist() == sorted(raw)
        files = {p: z.read(p) for p in z.namelist()}
    assert files == {**raw, "ui/Score.tsx": profile.candidate}
    assert _digest(files) == subject == report["subject"]
    assert set(report["components"]) == set(mixed_snapshot[3])
    assert report["first"] == one.json()["first"] and report["second"] == two.json()["second"]
    for suffix in ("html", "pdf"):
        content = client.get(url + suffix, headers=owner).content
        for label in (scope.run_id, subject, inventory, report["zip_artifact_id"]):
            assert label.encode() in content
    assert store.download(ACTOR, version) == original
    from backend.storage.database import state_write
    from backend.validation.finalize.mixed_delivery import deliveries

    with state_write(store.engine) as db:
        db.execute(
            deliveries.update().where(deliveries.c.run_id == scope.run_id).values(report=b"{}")
        )
    assert client.get(url + "report", headers=owner).status_code == 409
    assert client.get(url + "zip", headers=owner).status_code == 409
    print(
        "MIXED_RESULT",
        json.dumps(
            {
                k: report[k]
                for k in (
                    "run_id",
                    "inventory",
                    "subject",
                    "zip_artifact_id",
                    "boundaries",
                    "security",
                    "boundary_image",
                    "sandbox_image",
                    "preflight",
                    "existing_findings",
                    "first",
                    "second",
                    "components",
                )
            }
        ),
    )
