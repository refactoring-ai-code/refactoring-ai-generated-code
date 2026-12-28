"""Offline two-job approval contract. All tool and model responses are synthetic."""

import asyncio
import json
import re
from dataclasses import replace
from difflib import unified_diff
from hashlib import sha256

import pytest
from test_f11_candidates import (
    _ACTOR,
    _AFTER,
    _BEFORE,
    _CHAR,
    _ROOT,
    _RULE,
    _SRC,
    _TOOL,
    FIXED_TEST,
    SandboxReports,
)
from test_f11_candidates import prepare as prepare
from test_f11_retry import ScriptedProvider, _input
from test_f12_final import _client, _sources

from backend.analyzers.security.scanners import Observation
from backend.core.schemas.validation import finding_fingerprint, selection_fingerprint
from backend.refactoring.providers import Generation
from backend.refactoring.retry.service import RetryRequests
from backend.validation.candidates import analysis
from backend.validation.sandbox.reports import JavaReports

_SECOND = "finding:stock"
_RULE2 = "pmd/java/design/CyclomaticComplexity"
_EDITS = {_RULE: (_BEFORE, _AFTER), _RULE2: (b"return available;", b"return (available);")}


def _pair(bundle, selection, source):
    records = {r.id: r for r in bundle.records}
    line = source.splitlines().index(b"        return available;") + 1
    location = records["location:main"].model_copy(update={
        "id": "location:stock", "start_line": line, "end_line": line, "end_column": 26,
    })
    symbol = records["symbol:main"].model_copy(update={
        "id": "symbol:stock", "location_id": location.id,
        "name": "Inventory.availableStock", "signature": "int availableStock(String)",
    })
    evidence = records["evidence:analysis"]
    records[evidence.id] = evidence.model_copy(update={
        "location_ids": [*evidence.location_ids, location.id],
        "symbol_ids": [*evidence.symbol_ids, symbol.id],
    })
    second = records["finding:quality"].model_copy(update={
        "id": _SECOND, "rule_id": _RULE2, "location_ids": [location.id],
    })
    metric = records["metric:baseline"]
    records[metric.id] = metric.model_copy(update={"value": 2.0})
    snapshots = [*selection.snapshots, selection.snapshots[0].model_copy(update={
        "finding_id": _SECOND, "fingerprint": finding_fingerprint(second),
    })]
    return bundle.model_copy(update={"records": [*records.values(), location, symbol, second]}), (
        selection.model_copy(update={
            "snapshots": snapshots, "selected_finding_ids": [s.finding_id for s in snapshots],
            "fingerprint": selection_fingerprint(bundle.scope, snapshots),
        })
    )


class Provider(ScriptedProvider):
    async def generate(self, prompt, **_limits):
        packet = json.loads(prompt)
        self.prompts.append(packet["rule"])
        entry, = packet["files"]
        old, new = _EDITS[packet["rule"]]
        lines = [s + "\n" for s in entry["lines"]]
        revised = [s.replace(old.decode(), new.decode()) for s in lines]
        diff = "".join(unified_diff(lines, revised, "a/" + entry["alias"],
                                    "b/" + entry["alias"], n=1))
        return Generation(json.dumps({"diff": diff, "explanation": "Fixture."}), 350, 90, "test")


class Reports(SandboxReports):
    def execute(self, payload, *, collect_java_reports=False):
        result = super().execute(payload, collect_java_reports=collect_java_reports)
        if not collect_java_reports:
            return result
        cases = []
        for path in (_ROOT / FIXED_TEST, _CHAR / "InventoryCharacterizationTest.java"):
            for name in re.findall(r"void (\w+)\(", path.read_text()):
                cases.append(f'<testcase classname="org.genesis.pilot.{path.stem}" name="{name}"/>')
        xml = (f'<testsuite tests="{len(cases)}" failures="0" errors="0" skipped="0">'
               + "".join(cases) + "</testsuite>").encode()
        return replace(result, java_reports=JavaReports((xml,), result.java_reports.jacoco))


class Quality:
    def __init__(self):
        self.inputs = []

    def run(self, root, paths):
        assert paths == (_SRC,)
        source = (root / _SRC).read_bytes()
        self.inputs.append(source)
        rows = []
        for rule, (marker, _) in _EDITS.items():
            if marker in source:
                line = source[:source.index(marker)].count(b"\n") + 1
                group = "Design" if rule == _RULE2 else "Best Practices"
                rows.append(f'<violation rule="{rule.split("/")[-1]}" ruleset="{group}" '
                            f'beginline="{line}" endline="{line}" begincolumn="9" '
                            f'endcolumn="{9 + len(marker)}"/>')
        body = f'<file name="{_SRC}">{"".join(rows)}</file>' if rows else ""
        raw = f'<pmd version="{_TOOL.version}">{body}</pmd>'.encode()
        cpd = f'<pmd-cpd pmdVersion="{_TOOL.version}" />'.encode()
        return tuple(replace(_TOOL, tool_id=tool, raw=content,
                             report_sha256=sha256(content).hexdigest())
                     for tool, content in (("pmd", raw), ("cpd", cpd)))


@pytest.mark.parametrize(("indices", "risk"), [
    ((0,), False), ((1,), False), ((0, 1), False), ((0, 1), True),
], ids=["first-only", "second-only", "both", "combined-risk"])
def test_two_jobs(prepare, monkeypatch, indices, risk):
    prepared = prepare(retry=True, selection_fixture=_pair)
    scan = analysis.scan_tool

    def scan_pair(tool, root, sources, cache):
        report = scan(tool, root, sources, cache)
        if risk and tool == "gitleaks" and all(new in sources[_SRC] for _, new in _EDITS.values()):
            return replace(report, observations=(Observation("fixture-risk", _SRC, (0, 7)),))
        return report

    monkeypatch.setattr(analysis, "scan_tool", scan_pair)
    provider = Provider([])
    service, registry, request, options, original = _input(prepared, provider)
    options["effects"][_SECOND] = "evidence:analysis"
    runtime = Reports("success")
    quality = Quality()
    service.sandbox.runtime = runtime
    service.quality = quality
    worker = RetryRequests(service, registry, request.egress)
    results = asyncio.run(worker.run(request, **options))
    assert set(results) == {"finding:quality", _SECOND}
    assert sorted(provider.prompts) == sorted(_EDITS)
    for item in results.values():
        assert item.value.for_final_approval() is not None, item.value.history[-1].feedback
    files = _sources(original)
    source = files[_SRC]
    assert quality.inputs[::2] == [source, source]
    assert set(quality.inputs[1::2]) == {source.replace(*edit) for edit in _EDITS.values()}
    edits = {}
    for finding, item in results.items():
        candidate, diff, _ = item.value.for_final_approval()
        assert candidate.target_finding_id == finding
        assert candidate.diff_sha256 == sha256(diff).hexdigest()
        edits[candidate.id] = _EDITS[_RULE2 if finding == _SECOND else _RULE]

    monkeypatch.setattr("backend.validation.sandbox.docker.DockerSandbox", lambda _: runtime)
    monkeypatch.setattr("backend.validation.finalize.validation.QualityAnalyzer", lambda: quality)
    client, headers = _client(prepared, monkeypatch)
    owner, other = headers[_ACTOR], headers["actor:other"]
    key = {**owner, "Idempotency-Key": "pair-approval"}
    prefix = f"/api/analyses/{request.analysis_id}"
    endpoint = prefix + "/patch-approval"
    with client:
        assert client.get(endpoint, headers=other).status_code == 404
        menu = client.get(endpoint, headers=owner)
        assert menu.status_code == 200
        body = menu.json()
        choices = body["choices"]
        assert len(choices) == len({c["job_id"] for c in choices}) == 2
        assert {c["patch_id"] for c in choices} == set(edits)
        selected = [choices[i] for i in indices]
        proposal = {"schema_version": "1.0.0", "scope": body["scope"],
                    "snapshot_id": body["snapshot_id"], "selected": selected}
        swapped = [{**choices[0], "job_id": choices[1]["job_id"]}]
        assert client.post(endpoint, headers=key,
                           json={**proposal, "selected": swapped}).status_code == 409
        assert len(quality.inputs) == 4
        response = client.post(endpoint, headers=key, json=proposal)
        assert response.status_code == 200, response.text
        receipt = response.json()
        proof = receipt["combined_validation"]
        assert proof["validation_scope"] == "COMBINED"
        assert proof["workspace_kind"] == "FRESH_V0_COMBINATION"
        assert set(proof["candidate_ids"]) == {c["patch_id"] for c in selected}
        assert proof["behavior_status"] == "PASSED"
        assert proof["quality_outcome"] == "IMPROVED"
        assert receipt["selected"] == sorted(selected, key=lambda item: item["patch_id"])
        calls = len(runtime.calls)
        replay = {**proposal, "selected": selected[::-1]}
        assert client.post(endpoint, headers=key, json=replay).content == response.content
        changed = {**proposal, "selected": choices if len(selected) == 1 else choices[1:]}
        assert client.post(endpoint, headers=key, json=changed).status_code == 409
        assert len(runtime.calls) == calls
        expected = source
        for choice in selected:
            expected = expected.replace(*edits[choice["patch_id"]])
        assert quality.inputs[4:] == [source, expected]
        snapshots = service.sandbox.snapshots
        assert snapshots.download(_ACTOR, prepared[1].scope.version_id) == original
        report = client.get(prefix + "/report", headers=owner)
        assert report.status_code == 200
        assert report.json()["zip_artifact_id"] == receipt["artifact_id"]
        if risk:
            assert proof["security_status"] == "FINDINGS"
            assert receipt["verdict"] == "REJECTED"
            assert "NEW_SECURITY_FINDINGS" in receipt["reasons"]
            assert receipt["state"] == "UNVERIFIED" and receipt["artifact_id"] is None
            return
        assert receipt["verdict"] == "VALIDATED", receipt["reasons"]
        assert proof["security_status"] == "CLEAN"
        download = prefix + f'/artifacts/{receipt["artifact_id"]}/download'
        assert client.get(download, headers=other).status_code == 404
        archive = client.get(download, headers=owner)
        assert archive.status_code == 200
        assert receipt["artifact_id"] == "artifact:" + sha256(archive.content).hexdigest()
        assert _sources((None, archive.content)) == {**files, _SRC: expected}
        assert service.sandbox.snapshots.download(_ACTOR, prepared[1].scope.version_id) == original
