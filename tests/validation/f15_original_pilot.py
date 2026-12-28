"""Operator diagnostic for the unchanged Java pilot, no provider calls."""
from hashlib import sha256

from test_f08_issue_selection import ACTOR, CONSENT_VERSION, SOURCE_BYTES, upload
from test_f08_issue_selection import gate_api as gate_api
from test_f08_issue_selection import real_tools as real_tools

from backend.api.issue_analysis import run_analysis
from backend.api.issue_selection import IssueSelections
from backend.app.main import app
from backend.core.workflow import State
from backend.validation.test_adapters.java_pilot import SOURCE_SHA256


def test_original_pilot(gate_api, real_tools):
    assert sha256(SOURCE_BYTES).hexdigest() == SOURCE_SHA256
    client, owner, _ = gate_api
    version, _ = upload(client, owner, "f15-untouched", SOURCE_BYTES)
    store = app.state.input_service.snapshots
    saved = store.download(ACTOR, version["version_id"])
    analysis, state = run_analysis(store, ACTOR, version["version_id"], real_tools, CONSENT_VERSION)
    print("Baseline state", state)
    assert state == State.AWAITING_ISSUE_SELECTION
    bundle, passing = IssueSelections(store).findings(ACTOR, analysis)
    print("Passing test IDs", len(passing))
    print("Finding rules", sorted(r.rule_id for r in bundle.records if r.kind == "Finding"))
    assert passing
    assert store.download(ACTOR, version["version_id"]) == saved
