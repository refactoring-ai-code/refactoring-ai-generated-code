"""A project lock and the sandbox toolchain must never stand in for each other."""

import json

import pytest

from backend.analyzers.security.script_tools import _inputs, scan_profile


def test_only_exact_empty_profile_has_toolchain_scope(tmp_path):
    package = {"name": "test", "version": "1.0.0", "type": "module"}
    lock = {"name": "test", "version": "1.0.0", "lockfileVersion": 3,
            "requires": True, "packages": {"": package}}
    files = {"a/package.json": json.dumps(package).encode(),
             "a/package-lock.json": json.dumps(lock).encode(), "a/a.js": b""}
    name, raw = _inputs(files, "JAVASCRIPT")
    assert name == "package-lock.json" and len(json.loads(raw)["packages"]) > 1
    receipt = scan_profile(tmp_path, files, None, "JAVASCRIPT")
    assert receipt.status == "INCOMPLETE" and receipt.included == ()
    assert _inputs({**files, "more/package.json": b"{}"}, "JAVASCRIPT") is None
    lock["packages"]["node_modules/real"] = {"version": "1.0.0"}
    files["a/package-lock.json"] = json.dumps(lock).encode()
    assert _inputs(files, "JAVASCRIPT") is None
    files["a/package.json"] = b'{"name":"first","name":"test"}'
    with pytest.raises(ValueError):
        _inputs(files, "JAVASCRIPT")


def test_python_project_declarations_require_their_own_scan():
    files = {"app.py": b"pass", "pyproject.toml": b""}
    name, pins = _inputs(files, "PYTHON")
    assert name == "requirements.txt" and b"pytest==" in pins
    for path in ("pyproject.toml", "requirements.txt", "uv.lock", "setup.cfg", "setup.py"):
        assert _inputs({**files, path: b"project"}, "PYTHON") is None
