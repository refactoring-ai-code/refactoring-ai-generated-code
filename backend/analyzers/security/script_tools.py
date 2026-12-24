"""Offline toolchain evidence for explicitly dependency-free script profiles."""

import json
import re
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from .scanners import scan_tool

_ROOT = Path(__file__).resolve().parents[3]


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate manifest field.")
    return dict(pairs)


def _inputs(sources, language):
    if language == "PYTHON":
        # Only source and an empty project marker can qualify for this profile.
        if not sources or any(
            Path(path).name.casefold() == "setup.py"
            or not path.endswith(".py") and (Path(path).name != "pyproject.toml" or raw.strip())
            for path, raw in sources.items()
        ):
            return None
        recipe = (_ROOT / "infrastructure/sandbox/Dockerfile").read_bytes()
        pins = re.findall(rb"'([a-z]+==[0-9.]+) --hash=sha256:[0-9a-f]{64}'", recipe)
        if len(pins) != 6:
            raise ValueError("Python sandbox dependencies changed.")
        return "requirements.txt", b"\n".join(pins) + b"\n"
    if language not in {"JAVASCRIPT", "TYPESCRIPT"}:
        return None
    paths = [p for p in sources if not p.endswith((".js", ".ts", ".jsx", ".tsx"))]
    if len(paths) != 2:
        return None
    manifests = [Path(p) for p in paths if Path(p).name == "package.json"]
    if len(manifests) != 1:
        return None
    lock = manifests[0].with_name("package-lock.json").as_posix()
    if lock not in paths:
        return None
    package = json.loads(sources[manifests[0].as_posix()], object_pairs_hook=_unique)
    locked = json.loads(sources[lock], object_pairs_hook=_unique)
    if (not isinstance(package, dict) or set(package) != {"name", "version", "type"}
            or package["type"] != "module" or not all(isinstance(v, str) for v in package.values())
            or locked != {"name": package["name"], "version": package["version"],
                          "lockfileVersion": 3, "requires": True, "packages": {"": package}}):
        return None
    tools = _ROOT / "backend/language_adapters/javascript/toolchain/package-lock.json"
    return tools.name, tools.read_bytes()


def scan_profile(scratch, sources, cache, language):
    inputs = _inputs(sources, language)
    if inputs is None:
        return scan_tool("osv-scanner", scratch, sources, cache)
    name, raw = inputs
    result = scan_tool("osv-scanner", scratch, {name: raw}, cache)
    # Never attribute tool dependencies to an uploaded path. Block on tool advisories.
    clean = result.status == "COMPLETED" and not result.observations
    digest = sha256(raw).hexdigest()
    config = (sha256((result.config_sha256 + digest).encode()).hexdigest()
              if result.config_sha256 else None)
    return replace(
        result, config_sha256=config, included=(), excluded=len(sources), observations=(),
        status="COMPLETED" if clean else "INCOMPLETE",
        reason=f"No declared project dependencies. Sandbox {name} sha256={digest}, "
               f"OSV {result.status}, advisories={len(result.observations)}.",
    )
