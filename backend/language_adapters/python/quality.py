"""Ruff quality observations from the verified source bytes."""

import json
import platform
import re
import subprocess
import sys
from hashlib import sha256
from time import monotonic

from backend.core.schemas.validation import canonical_sha256, metric_comparison_key
from backend.language_adapters.capabilities import CapabilityState

from .records import DETERMINISTIC, Records, proof, provenance

_COMMAND = [sys.executable, "-I", "-m", "ruff"]
_ARGS = (
    "check", "--isolated", "--no-cache", "--ignore-noqa", "--target-version=py313",
    "--select=E4,E7,E9,F,C90", "--output-format=json", "--stdin-filename=snapshot.py", "-",
)
_RULESET = "genesis-python-ruff-v1"
_VERSION = re.compile(r"ruff ([0-9]+(?:\.[0-9]+){2}(?:[a-z0-9.+-]+)?)")
_RULE = re.compile(r"(?:[A-Z]+\d+|invalid-syntax)")


def _invoke(args, timeout, *, source=None):
    return subprocess.run(
        [*_COMMAND, *args], input=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=timeout, check=False,
    )


def _span(item: dict) -> tuple:
    start, end = item["location"], item["end_location"]
    span = start["row"], start["column"], end["row"], end["column"]
    if any(type(value) is not int or value < 1 for value in span):
        raise ValueError("unexpected Ruff position")
    return span


def measure_quality(records: Records, paths: tuple[str, ...]):
    budget = monotonic() + 20
    observations = []
    digests = []
    try:
        version_result = _invoke(("--version",), 5)
        version_match = _VERSION.fullmatch(version_result.stdout.decode("ascii").strip())
        if version_result.returncode or version_match is None:
            raise ValueError("unverified Ruff version")
        version = version_match[1]
        for path in paths:
            time_left = budget - monotonic()
            if time_left <= 0:
                raise ValueError("quality time budget exhausted")
            result = _invoke(_ARGS, min(time_left, 5), source=records.sources[path])
            if result.returncode not in (0, 1) or len(result.stdout) > 1024 * 1024:
                raise ValueError("invalid Ruff execution result")
            items = json.loads(result.stdout)
            if not isinstance(items, list) or bool(items) != (result.returncode == 1):
                raise ValueError("invalid Ruff report")
            digests.append({"path": path, "sha256": sha256(result.stdout).hexdigest()})
            for item in items:
                code = item["code"]
                if _RULE.fullmatch(code) is None:
                    raise ValueError("invalid Ruff rule")
                observations.append((path, code, _span(item)))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        reason = "Ruff did not return a complete versioned JSON result"
        return CapabilityState("UNAVAILABLE", reason, confidence_reason=reason), None, {
            "status": "UNAVAILABLE", "reason": reason,
        }

    tool = provenance("ruff", version, {"ruleset": _RULESET, "arguments": list(_ARGS)})
    evidence_id = records.id("evidence", "quality")
    location_ids = []
    for index, (path, code, span) in enumerate(observations):
        key = ("ruff", path, index)
        location = records.location(path, span, key)
        location_ids.append(location["id"])
        # F14-PY reports findings without opening a Python patch-validation path.
        records.add(
            "Finding", records.id("finding", *key), classification="QUALITY_REFACTOR",
            category="COMPLEXITY" if code.startswith("C90") else "QUALITY",
            rule_id=code, tool=tool, location_ids=[location["id"]],
            evidence_ids=[evidence_id], confidence=DETERMINISTIC,
            eligibility="INELIGIBLE", eligibility_reason="Python safe patching is not validated",
            status="OPEN",
        )
    records.evidence("quality", tool, digests, locations=location_ids)
    comparison = {
        "tool": tool, "rule_set_version": _RULESET, "rule_set_reason": None,
        "measurement_scope_sha256": canonical_sha256({"paths": list(paths), "unit": "finding"}),
        "environment_sha256": canonical_sha256({
            "system": platform.system(), "machine": platform.machine(), "ruff": version,
        }),
        "environment_reason": None, "test_suite_sha256": None, "test_suite_state": "NOT_APPLICABLE",
    }
    metric = records.add(
        "Metric", records.id("metric", "ruff_finding_count"), name="ruff_finding_count",
        unit="COUNT", currency_code=None, phase="BASELINE", value=len(observations),
        measurement="MEASURED", reason=None, comparison=comparison,
        direction="LOWER_IS_BETTER", population="NONE", denominator=None, attempt_ids=[],
        evidence_ids=[evidence_id],
    )
    metric["comparison_key"] = metric_comparison_key(metric)
    return (
        CapabilityState("SUPPORTED", confidence=1.0, limitations=("fixed Ruff ruleset",)),
        proof(tool, evidence_id, ("ruff", version)),
        {"status": "COMPLETED", "tool": tool, "findings": len(observations)},
    )
