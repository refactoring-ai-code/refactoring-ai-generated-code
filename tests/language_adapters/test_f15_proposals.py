"""Exact file edits and atomic targets. Model responses here are synthetic."""

import json
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.core.schemas.models import (
    ContractBundle,
    FileIdentity,
    Finding,
    IssueSelection,
    ModelProvenance,
    Scope,
    SourceLocation,
    Symbol,
    ToolProvenance,
)
from backend.core.schemas.patch_jobs import VERSION, read_proposal
from backend.refactoring.context.gate1 import ApprovedSelection
from backend.refactoring.job_proposal import propose
from backend.refactoring.providers import GenerationFailed

MODEL = ModelProvenance(
    provider="fixture",
    model="fixture",
    revision="test",
    revision_reason=None,
    settings={},
    settings_reason=None,
)
RAW = b"import math\n\ndef a(x):\n    return x + 0\n\ndef b(y):\n    return y + 0\n"
ID = "finding:test"


def approval(*, file):
    scope = Scope(
        project_id="project:p",
        analysis_id="analysis:a",
        run_id="run:r",
        version_id="version:v",
        source_revision="1" * 40,
        baseline_sha256="2" * 64,
    )
    item = FileIdentity(
        id="file:one",
        path="sample.py",
        sha256=sha256(RAW).hexdigest(),
        subject_sha256=scope.baseline_sha256,
        is_symlink=False,
        protected_test=False,
        frozen=False,
    )
    records = []
    for name, line in (("a", 3), ("b", 6), ("import", 1)):
        symbol = None if line == 1 else "symbol:" + name
        loc = SourceLocation.model_construct(
            id="location:" + name,
            path=item.path,
            file_id=item.id,
            file_sha256=item.sha256,
            resolution="RESOLVED",
            start_line=line,
            end_line=line if not symbol else line + 1,
            start_column=8 if not symbol else 1,
            end_column=12 if not symbol else 17,
            symbol_id=symbol,
        )
        records.append(loc)
        if symbol:
            records.append(
                Symbol.model_construct(id=symbol, location_id=loc.id, resolution="RESOLVED")
            )
    finding = Finding.model_construct(
        id=ID,
        scope=scope,
        classification="QUALITY_REFACTOR",
        status="OPEN",
        eligibility="ELIGIBLE",
        rule_id="F401" if file else "fixture",
        tool=ToolProvenance.model_construct(tool_id="ruff", version="0.17.4"),
        location_ids=["location:import"] if file else ["location:b", "location:a"],
    )
    selection = IssueSelection.model_construct(
        id="selection:s", scope=scope, selected_finding_ids=[ID], eligibility="ELIGIBLE"
    )
    bundle = ContractBundle.model_construct(
        scope=scope, files=[item], records=[*records, finding, selection]
    )
    return ApprovedSelection(bundle, selection, {item.path: RAW})


def test_exact_ruff_import_fix_and_version_boundary():
    approved = approval(file=True)
    proposal, diff = propose(approved, ID, negotiated=VERSION, masks={})
    assert proposal.origin.kind == "TOOL" and proposal.origin.rule == "F401"
    assert proposal.origin.tool.version == "0.17.4"
    assert b"-import math\n" in diff and approved.sources["sample.py"] == RAW
    assert proposal.targets[0].symbol_id is None
    raw = proposal.model_dump_json().encode()
    assert read_proposal(raw, negotiated=VERSION) == proposal
    with pytest.raises(ValidationError):
        read_proposal(raw, negotiated="1.0.0")
    with pytest.raises(GenerationFailed):
        propose(approved, ID, negotiated=VERSION, masks={"sample.py": {1}})
    data = json.loads(raw)
    data["origin"]["model"] = MODEL.model_dump()
    with pytest.raises(ValidationError):
        read_proposal(json.dumps(data).encode(), negotiated=VERSION)
    fixture = Path(__file__).parents[1] / "contracts/fixtures/core.json"
    patch = next(
        r for r in json.loads(fixture.read_bytes())["records"] if r["kind"] == "PatchCandidate"
    )
    assert read_proposal(json.dumps(patch).encode(), negotiated="1.0.0").id == patch["id"]


def test_atomic_proposal_rejects_partial_or_signature_changes():
    approved = approval(file=False)
    changes = {"symbol:a": "def a(x):\n    return x", "symbol:b": "def b(y):\n    return y"}

    def build(values):
        return propose(approved, ID, negotiated=VERSION, masks={}, model=MODEL, replacements=values)

    proposal, diff = build(changes)
    assert [target.symbol_id for target in proposal.targets] == list(changes)
    assert diff.count(b"-    return") == 2
    assert proposal.diff_sha256 == sha256(diff).hexdigest()
    for invalid in (
        {"symbol:a": changes["symbol:a"]},
        {**changes, "symbol:c": "other"},
        {**changes, "symbol:b": "def b(y):\n    return y + 0"},
        {**changes, "symbol:b": "def b(z):\n    return z"},
    ):
        with pytest.raises(GenerationFailed):
            build(invalid)


def test_file_level_replacement_is_limited_to_approved_assignment_value():
    raw = b"LIMIT = 1 + 0\n\ndef check():\n    return LIMIT\n"
    original = approval(file=True)
    item = original.bundle.files[0].model_copy(update={"sha256": sha256(raw).hexdigest()})
    location, finding, selection = original.bundle.records[-3:]
    location = location.model_copy(update={
        "start_column": 9, "end_column": 14, "file_sha256": item.sha256,
    })
    finding = finding.model_copy(update={"rule_id": "fixture"})
    bundle = original.bundle.model_copy(update={
        "files": [item], "records": [location, finding, selection],
    })
    approved = ApprovedSelection(bundle, selection, {item.path: raw})

    def build(value):
        return propose(approved, ID, negotiated=VERSION, masks={}, model=MODEL,
                       replacements={location.id: value})

    proposal, diff = build("1")
    assert proposal.targets[0].symbol_id is None
    assert b"+LIMIT = 1\n" in diff and b"return LIMIT" not in diff
    for invalid in ("1\nEXTRA = 0", "1; EXTRA = 0", "other()", "lambda: 1"):
        with pytest.raises(GenerationFailed):
            build(invalid)


def test_partial_quality_improvement_cannot_clear_an_atomic_finding():
    from backend.validation.candidates.analysis import _compare_warnings

    approved = approval(file=False)
    finding = approved.bundle.records[-2]
    locations = [r for r in approved.bundle.records if r.id in finding.location_ids]
    rows = [(loc.path, finding.rule_id, (
        loc.start_line, loc.start_column, loc.end_line, loc.end_column,
    )) for loc in locations]
    assert len(rows) == 2
    result = _compare_warnings(None, {}, None, [rows, rows[:1]], finding, locations, "ruff")
    assert result.outcome == "NOT_COMPARABLE" and result.reason == "ATOMIC_TARGET_REMAINS"
