"""Opt-in real local review of the authenticated Python upload. Cloud reply stays synthetic."""

import asyncio
import json
import os
from dataclasses import asdict

import pytest
from test_f08_issue_selection import ACTOR
from test_f08_issue_selection import gate_api as gate_api
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot
from test_f15_product import exercise

from backend.analyzers.local_llm import LocalReview, Runtime
from backend.analyzers.security.pipeline import MASK
from backend.analyzers.security.snapshot import InvalidSnapshot
from backend.workers.local_security import review_unit


class CheckedRuntime(Runtime):
    masked = False

    def _request(self, path, payload=None):
        if payload:
            request = json.dumps(payload)
            if "private-fixture-marker" in request:
                raise RuntimeError("Unmasked fixture")
            if path in {"/apply-template", "/v1/chat/completions"}:
                if MASK not in request:
                    raise RuntimeError("Mask absent")
                self.masked = True
        return super()._request(path, payload)


def review(store, analysis, bundle, source):
    scope = bundle.scope
    digest = scope.baseline_sha256
    symbol, = [r for r in bundle.records if r.kind == "Symbol" and r.name == "normalize"]
    port = int(os.environ["GENESIS_F15_LOCAL_PORT"])
    runtime = CheckedRuntime(f"http://127.0.0.1:{port}/v1", timeout=180)

    limit = int(os.environ.get("GENESIS_F15_FINDINGS", "3"))

    def run(path):
        return asyncio.run(review_unit(
            store, ACTOR, analysis, reviewer=LocalReview(runtime, max_findings=limit),
            symbol_id=symbol.id, authorized_path=path, masks=frozenset({2}),
        ))

    with pytest.raises(InvalidSnapshot):
        run("wrong.py")
    result = run(source)
    scan = result.scan
    scanners = scan.public["scanners"]
    assert len(scanners) == 3 and all(r["status"] == "COMPLETED" for r in scanners)
    assert result.scan.bundle.scope == scope
    print(json.dumps({
        "source_sha256": digest, "scanners": scanners, "limit": limit,
        "mask_verified": runtime.masked, "status": result.status, "reason": result.reason,
        "profile": asdict(result.profile) if result.profile else None,
        "units": [asdict(item) for item in result.units],
        "categories": [item["category"] for item in result.evidence_receipts],
    }))
    assert runtime.masked and result.status == "COMPLETED" and result.units


def test_uploaded_local_review(gate_api, mixed_snapshot, tmp_path, monkeypatch):
    exercise(gate_api, mixed_snapshot, tmp_path, monkeypatch, "service", "python", "score.py",
             review_hook=review)
