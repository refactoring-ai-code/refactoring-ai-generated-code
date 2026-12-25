"""Exact file-level Ruff correction through both product gates."""

from test_f08_issue_selection import gate_api as gate_api
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot
from test_f15_product import exercise


def test_pinned_import_fix_without_model(gate_api, mixed_snapshot, tmp_path, monkeypatch):
    exercise(gate_api, mixed_snapshot, tmp_path, monkeypatch, "service", "python", "score.py",
             tool=True)


def test_atomic_python_job(gate_api, mixed_snapshot, tmp_path, monkeypatch):
    exercise(gate_api, mixed_snapshot, tmp_path, monkeypatch, "service", "python", "score.py",
             mode="atomic")


def test_python_expression_job(gate_api, mixed_snapshot, tmp_path, monkeypatch):
    exercise(gate_api, mixed_snapshot, tmp_path, monkeypatch, "service", "python", "score.py",
             mode="expression")
