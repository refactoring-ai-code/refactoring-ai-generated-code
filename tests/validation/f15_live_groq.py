"""Explicit operator smoke only. Outside automatic discovery and all hosted test jobs."""

import os

import pytest
from test_f08_issue_selection import gate_api as gate_api
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot
from test_f15_product import exercise


@pytest.mark.parametrize(("root", "language", "relative"), [
    ("service", "python", "score.py"),
    ("client", "javascript", "src/score.js"),
    ("web", "typescript", "src/score.ts"),
    ("go", "go", "normalize.go"),
])
def test_live(gate_api, mixed_snapshot, tmp_path, monkeypatch, root, language, relative):
    if os.environ.get("GENESIS_F15_GROQ_SMOKE") != "1" or os.environ.get("CI"):
        pytest.fail("Manual opt-in is required outside CI.")
    exercise(gate_api, mixed_snapshot, tmp_path, monkeypatch, root, language, relative, live=True)
