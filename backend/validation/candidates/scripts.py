"""Re-run a routed script component on V0 and a sealed derivative."""

import json
from dataclasses import dataclass
from hashlib import sha256

from backend.core.schemas.validation import canonical_sha256
from backend.language_adapters.javascript import sandbox as web
from backend.language_adapters.python import sandbox as py
from backend.language_adapters.router import UNKNOWN_LANGUAGE, Component, route
from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.sandbox.service import (
    FrozenTests,
    _encode,
    _outcome,
    _python_plan,
    _valid_command,
)


@dataclass(frozen=True)
class ScriptPilot:
    component: Component
    frozen: FrozenTests


def script_pair(runtime, pilot, metadata, scope, before, after, subject):
    """Verify both inventories before invoking the container. Never trust a supplied argv."""
    component, frozen = pilot.component, pilot.frozen
    suite = frozen.suite
    routed = route(metadata["manifest"])
    python = component.language == "PYTHON"
    if (component not in routed.components or set(before) != set(after)
            or component.language not in {"PYTHON", "JAVASCRIPT", "TYPESCRIPT"}
            or json.loads(frozen.manifest).get("case_ids") != suite.case_ids):
        raise SnapshotCorrupt("Unverified script component or suite.")
    sealed = frozen.verify(before)
    frozen.verify(after)
    if python:
        plan = _python_plan(component, metadata, before, sealed)
        allowed = plan.coverage_paths
        paths = [item.path for item in routed.files
                 if item.component_id == component.component_id
                 or (item.component_root == component.root and item.status == UNKNOWN_LANGUAGE)]
    else:
        plan = web.plan_tests(component, before, sealed)
        allowed = plan.sources
        paths = [*plan.tests, *plan.sources, plan.manifest_path, plan.lock_path]
    argv = plan.command()
    if not _valid_command(argv) or any(
        before[path] != after[path] and path not in allowed for path in before
    ):
        raise SnapshotCorrupt("Changes outside the routed source scope.")
    command = canonical_sha256(list(argv))
    options = {"collect_python_reports" if python else "collect_jsts_reports": True}

    def run(files, digest):
        selected = {path: files[path] for path in paths}
        hashes = {path: sha256(raw).hexdigest() for path, raw in selected.items()}
        runtime_result = runtime.execute(_encode(argv, selected, hashes, **options), **options)
        if python:
            observation = py.observe_tests(runtime_result, suite)
            tests = observation[0] if observation else None
        else:
            report = web.observed_report(runtime_result)
            tests = web.observe_tests(report, suite, runtime_result) if report else None
        receipt = _outcome(
            scope, "test", runtime_result, command, digest, canonical_sha256([
                {"path": p, "sha256": hashes[p]} for p in sorted(hashes)
            ]), suite.sha256, behavior_status=tests["outcome"] if tests else "UNVERIFIED",
        )
        if receipt.evidence is None or not tests:
            raise ValueError("Missing test evidence.")
        if python:
            proof = py.collect_test_evidence(
                receipt.evidence, runtime_result, plan, suite, command, observation,
            )
        else:
            proof = web.collect_evidence(
                receipt.evidence, runtime_result, plan, suite, command, report, tests,
            )
        return receipt, proof

    build = None
    if component.language != "TYPESCRIPT":
        # Parse every production source without importing or executing uploaded code.
        program = (
            "import sys, pathlib\n"
            "for p in sys.argv[1:]: compile(pathlib.Path(p).read_bytes(), p, 'exec')"
            if python else
            "import sys, subprocess\n"
            "for p in sys.argv[1:]: "
            "subprocess.run(['/opt/genesis/jsts-node', '--check', '/work/' + p], check=True)"
        )
        check = ("/usr/local/bin/python", "-IB", "-c", program, *sorted(allowed))
        if not allowed or not _valid_command(check):
            raise SnapshotCorrupt("Invalid compiler input.")
        inputs = {path: after[path] for path in paths}
        hashes = {path: sha256(raw).hexdigest() for path, raw in inputs.items()}
        build = _outcome(
            scope, "build", runtime.execute(_encode(check, inputs, hashes)),
            canonical_sha256(list(check)), subject, canonical_sha256(hashes), suite.sha256,
        )
    return run(before, scope.baseline_sha256), run(after, subject), build


def script_quality(data, identity, component, before, after, target, locations, metrics):
    """Re-execute the same adapter with the same component and pinned measurement context."""
    from backend.core.schemas.models import Metric
    from backend.language_adapters.analysis import _identifier
    from backend.language_adapters.javascript.adapter import analyze_ecmascript
    from backend.language_adapters.python.adapter import analyze_component

    from .analysis import Quality, _compare_warnings

    language = component.language
    analyze = analyze_component if language == "PYTHON" else analyze_ecmascript
    tool = "ruff" if language == "PYTHON" else "eslint"
    name = tool + "_finding_count"
    if (target.tool.tool_id != tool or not locations
            or any(loc.path not in component.paths for loc in locations)
            or (len(locations) > 1 and (tool, target.rule_id) != ("ruff", "E712"))):
        return Quality(reason="TARGET_SCOPE_UNVERIFIED")
    warnings = []
    context = None
    for raw, digest in ((before, identity["scope"].baseline_sha256),
                        (after, identity["subject_sha256"])):
        base = {
            **identity, "scope": identity["scope"].model_dump(mode="json"),
            "subject_sha256": digest,
        }
        files = {
            path: {"id": _identifier("file", digest, path), "path": path,
                   "sha256": sha256(raw[path]).hexdigest(), "subject_sha256": digest,
                   "is_symlink": False, "frozen": False, "protected_test": False}
            for path in component.paths
        }
        records, _, status, _ = analyze(
            component, base=base, identify=_identifier, files=files, sources=raw,
        )
        observed = [Metric.model_validate(item) for item in records
                    if item["kind"] == "Metric" and item["name"] == name]
        if (len(observed) != 1 or status["parsed_files"] != len(component.paths)
                or observed[0].measurement != "MEASURED"):
            return Quality(reason="QUALITY_REPORT_UNVERIFIED")
        current = observed[0].comparison
        if (current.tool != target.tool or (context is not None and current != context)
                or not any(m.phase == "BASELINE" and m.name == name
                           and m.subject_sha256 == identity["scope"].baseline_sha256
                           and m.measurement == "MEASURED" and m.comparison == current
                           and (context is not None or m.value == observed[0].value)
                           for m in metrics)):
            return Quality(reason="QUALITY_PROVENANCE_MISMATCH")
        context = current
        by_id = {row["id"]: row for row in records}
        rows = []
        for item in records:
            if item["kind"] != "Finding":
                continue
            loc = by_id[item["location_ids"][0]]
            if loc["resolution"] != "RESOLVED":
                return Quality(reason="QUALITY_REPORT_UNVERIFIED")
            rows.append((loc["path"], item["rule_id"], (
                loc["start_line"], loc["start_column"], loc["end_line"], loc["end_column"],
            )))
        warnings.append(rows)
    return _compare_warnings(data, identity, context, warnings, target, locations, tool)
