"""Internal, fail-closed checks for a single mixed derivative. No HTTP inputs."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from hashlib import sha256

from backend.core.schemas.models import Scope
from backend.core.schemas.validation import canonical_sha256
from backend.language_adapters.router import route
from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.candidates.workspace import manifest_bytes
from backend.validation.sandbox.service import FrozenTests


@dataclass(frozen=True, order=True)
class Boundary:
    caller: str
    callee: str
    contract: str


@dataclass(frozen=True)
class ReactSeal:
    """Operator-pinned external suite. No manifest can supply an executable."""

    baseline: str
    candidate: str
    toolchain: str
    test_ids: tuple[str, ...]

    @property
    def digest(self):
        return canonical_sha256(
            [self.baseline, self.candidate, self.toolchain, list(self.test_ids)]
        )


@dataclass(frozen=True)
class Profile:
    root: str
    language: str
    adapter: str
    files: tuple[str, ...]
    suite: FrozenTests | ReactSeal


@dataclass(frozen=True)
class Inventory:
    scope: Scope
    owner: str
    selection: str
    sources_sha256: str
    components: tuple[Profile, ...]
    edges: tuple[Boundary, ...]

    @property
    def digest(self) -> str:
        return canonical_sha256(
            {
                "version": 1,
                "owner": self.owner,
                "selection": self.selection,
                "scope": self.scope.model_dump(mode="json"),
                "sources": self.sources_sha256,
                "components": [
                    [
                        p.root,
                        p.language,
                        p.adapter,
                        list(p.files),
                        p.suite.digest if isinstance(p.suite, ReactSeal) else p.suite.suite.sha256,
                    ]
                    for p in self.components
                ],
                "edges": [[e.caller, e.callee, e.contract] for e in self.edges],
            }
        )


def _digest(files):
    return sha256(manifest_bytes(files)).hexdigest()


def _java_inputs(files, paths, suite):
    from backend.api.issue_analysis import _pilot_inputs
    from backend.validation.candidates.pilot import JavaPilot
    from backend.validation.test_adapters.java_pilot import (
        FIXED_TEST,
        UPLOADED_POM,
        UPLOADED_SOURCE,
    )

    frozen, characterization = _pilot_inputs()
    if (
        suite != frozen
        or set(paths) != {UPLOADED_SOURCE, FIXED_TEST}
        or not {UPLOADED_POM, UPLOADED_SOURCE, FIXED_TEST} <= files.keys()
    ):
        raise SnapshotCorrupt("Invalid mixed Java pilot.")
    pilot = JavaPilot(UPLOADED_SOURCE, UPLOADED_POM, FIXED_TEST, frozen, characterization)
    return pilot, {p: files[p] for p in (UPLOADED_SOURCE, UPLOADED_POM, FIXED_TEST)}


def _verify_java(pilot, base, trial):
    try:
        pilot.prepare(base, trial)
    except ValueError as error:
        raise SnapshotCorrupt("Mixed Java pilot integrity mismatch.") from error


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate service link field.")
    return fields


def _verify_links(sources, edges):
    """One unambiguous declaration per directed contract across all roots."""
    observed = set()
    for path, raw in sources.items():
        if path.rsplit("/", 1)[-1] != "service-links.json":
            continue
        try:
            links = json.loads(raw, object_pairs_hook=_unique_fields)["observations"]
            if not isinstance(links, list) or not links:
                raise ValueError
            for link in links:
                edge = Boundary(link["from"], link["to"], link["boundary"])
                if edge not in edges or edge in observed:
                    raise ValueError
                observed.add(edge)
        except (ValueError, KeyError, TypeError, RecursionError) as error:
            raise SnapshotCorrupt("Unverified service boundary.") from error


def bind_inventory(
    snapshots,
    actor: str,
    scope: Scope,
    selection: str,
    suites: Mapping[str, FrozenTests | ReactSeal],
    edges: tuple[Boundary, ...],
) -> Inventory:
    """Bind an operator-reviewed graph to the authenticated immutable snapshot."""
    metadata = snapshots.describe(actor, scope.version_id)
    with snapshots.engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        digest, sources = snapshots.verify_files(db, actor, scope.version_id)
    if (
        not selection
        or digest != scope.baseline_sha256
        or metadata["project_id"] != scope.project_id
    ):
        raise SnapshotCorrupt("Mixed baseline mismatch.")
    plan = route(metadata["manifest"])
    roots = {c.root for c in plan.components}
    if len(roots) < 2 or len(roots) != len(plan.components) or roots != set(suites):
        raise SnapshotCorrupt("Missing or ambiguous mixed root.")
    if any(
        not isinstance(edge, Boundary)
        or not all(isinstance(v, str) for v in (edge.caller, edge.callee, edge.contract))
        for edge in edges
    ):
        raise SnapshotCorrupt("Malformed mixed dependency.")
    if len(set(edges)) != len(edges) or any(
        edge.caller not in roots
        or edge.callee not in roots
        or edge.caller == edge.callee
        or not edge.contract.strip()
        for edge in edges
    ):
        raise SnapshotCorrupt("Invalid mixed dependency.")
    _verify_links(sources, edges)
    components = []
    owned = set()
    for component in sorted(plan.components, key=lambda c: c.root):
        suite = suites[component.root]
        if not component.adapter_id or owned.intersection(component.paths):
            raise SnapshotCorrupt("Ambiguous component ownership.")
        owned.update(component.paths)
        if isinstance(suite, ReactSeal):
            if (
                component.root != "ui"
                or component.language != "TYPESCRIPT"
                or set(component.paths) != {"ui/Score.tsx"}
                or not suite.test_ids
                or len(set(suite.test_ids)) != len(suite.test_ids)
                or any(
                    not re.fullmatch("[a-f0-9]{64}", key)
                    for key in (suite.baseline, suite.candidate, suite.toolchain)
                )
                or suite.baseline != _digest(sources)
            ):
                raise SnapshotCorrupt("Invalid external React test seal.")
            components.append(
                Profile(
                    component.root, component.language, component.adapter_id, component.paths, suite
                )
            )
            continue
        if component.language == "JAVA":
            pilot, subset = _java_inputs(sources, component.paths, suite)
            _verify_java(pilot, subset, subset)
            tests = {pilot.fixed_test}
        else:
            tests = suite.verify(sources)
        if (
            not tests
            or not set(tests) <= set(component.paths)
            or json.loads(suite.manifest).get("case_ids") != suite.suite.case_ids
            or len(set(suite.suite.case_ids)) != len(suite.suite.case_ids)
            or suite.suite.id != "suite:" + suite.suite.sha256
        ):
            raise SnapshotCorrupt("Tests outside component.")
        components.append(
            Profile(
                component.root, component.language, component.adapter_id, component.paths, suite
            )
        )
    # Build metadata, locks, manifests and unrouted paths are immutable in this version.
    return Inventory(
        scope, actor, selection, _digest(sources), tuple(components), tuple(sorted(edges))
    )


def verify_derivative(
    plan: Inventory,
    before: dict[str, bytes],
    after: dict[str, bytes],
    *,
    actor: str,
    scope: Scope,
    selection: str,
) -> str:
    if (
        (actor, scope, selection) != (plan.owner, plan.scope, plan.selection)
        or _digest(before) != plan.sources_sha256
        or before.keys() != after.keys()
    ):
        raise SnapshotCorrupt("Mixed snapshot mismatch.")
    changed = {p for p in before if before[p] != after[p]}
    allowed = set()
    for component in plan.components:
        if isinstance(component.suite, ReactSeal):
            if (
                component.suite.baseline != _digest(before)
                or component.suite.candidate != _digest(after)
                or changed != {"ui/Score.tsx"}
            ):
                raise SnapshotCorrupt("Mixed candidate differs from the reviewed React correction.")
            allowed.add("ui/Score.tsx")
            continue
        if component.language == "JAVA":
            pilot, base = _java_inputs(before, component.files, component.suite)
            _, trial = _java_inputs(after, component.files, component.suite)
            _verify_java(pilot, base, trial)
            allowed.add(pilot.source)
            continue
        protected = component.suite.verify(before)
        component.suite.verify(after)
        allowed.update(set(component.files) - protected.keys())
    if not changed or not changed <= allowed:
        raise SnapshotCorrupt("Unsupported mixed derivative.")
    return _digest(after)


def _valid_test_runtime(receipt):
    # JSON false and 0.0 compare equal to zero but are not process exit codes.
    code = receipt["container_exit_code"]
    command = receipt["command_sha256"]
    image = receipt["image_id"]
    return (
        type(code) is int
        and code == 0
        and isinstance(command, str)
        and re.fullmatch(r"[0-9a-f]{64}", command) is not None
        and isinstance(image, str)
        and re.fullmatch(r"sha256:[0-9a-f]{64}", image) is not None
    )


def _check_script_receipts(data, scope, profile, paths, before, after, subject):
    """Require one baseline and one trial, both for this exact routed root."""
    expected = {
        scope.baseline_sha256: _digest({p: before[p] for p in paths}),
        subject: _digest({p: after[p] for p in paths}),
    }
    environment = set()
    seen = set()
    for record in data.records:
        if record.kind != "Evidence" or record.tool.tool_id != "docker-isolated-worker":
            continue
        raw = data.payloads.get(record.artifact_id)
        if not raw or record.artifact_id != "artifact:" + sha256(raw).hexdigest():
            raise SnapshotCorrupt("Missing or damaged mixed receipt.")
        try:
            receipt = json.loads(raw)
        except (ValueError, RecursionError) as error:
            raise SnapshotCorrupt("Malformed mixed receipt.") from error
        required = {
            "operation",
            "manifest_sha256",
            "source_sha256",
            "frozen_suite_sha256",
            "run_id",
            "version_id",
            "analysis_id",
            "source_revision",
            "image_id",
            "environment_sha256",
            "execution_status",
            "container_exit_code",
            "behavior_status",
            "command_sha256",
        }
        if not isinstance(receipt, dict) or not required <= receipt.keys():
            raise SnapshotCorrupt("Malformed mixed receipt.")
        if receipt["operation"] == "build":
            continue
        key = record.subject_sha256
        if (
            receipt["operation"] != "test"
            or not _valid_test_runtime(receipt)
            or key not in expected
            or key in seen
            or record.scope != scope
            or receipt["manifest_sha256"] != key
            or receipt["source_sha256"] != expected[key]
            or receipt["frozen_suite_sha256"] != profile.suite.suite.sha256
            or receipt["run_id"] != scope.run_id
            or receipt["version_id"] != scope.version_id
            or receipt["analysis_id"] != scope.analysis_id
            or receipt["source_revision"] != scope.source_revision
            or not receipt["environment_sha256"]
            or receipt["environment_sha256"] != record.tool.config_sha256
            or receipt["execution_status"] != "COMPLETED"
            or receipt["behavior_status"] != "PASSED"
            or record.verification != "VERIFIED"
        ):
            raise SnapshotCorrupt("Mismatched mixed receipt.")
        seen.add(key)
        environment.add(
            (receipt["environment_sha256"], receipt["image_id"], receipt["command_sha256"])
        )
    if len(seen) != 2 or len(environment) != 1:
        raise SnapshotCorrupt("Incomplete mixed receipt pair.")


def regressions(worker, plan: Inventory, after, *, actor, scope, selection, boundary_runner=None):
    """Re-run each component against the same subject, including unchanged roots."""
    from backend.core.workflow import utc_now
    from backend.validation.candidates.analysis import Measurements
    from backend.validation.candidates.profiles import component_pilot
    from backend.validation.candidates.scripts import ScriptPilot
    from backend.validation.candidates.service import (
        _run_regression,
        _run_sealed_regression,
        _script_regression,
    )

    snapshots = worker.snapshots
    metadata = snapshots.describe(actor, scope.version_id)
    if not worker._authorized(actor, scope, metadata):
        raise SnapshotCorrupt("Mixed dynamic consent unavailable.")
    with snapshots.engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        _, before = snapshots.verify_files(db, actor, scope.version_id)
    if (
        bind_inventory(
            snapshots,
            actor,
            scope,
            selection,
            {p.root: p.suite for p in plan.components},
            plan.edges,
        )
        != plan
    ):
        raise SnapshotCorrupt("Inventory differs from V0.")
    subject = verify_derivative(plan, before, after, actor=actor, scope=scope, selection=selection)
    identity = dict(
        schema_version="1.0.0", scope=scope, subject_sha256=subject, recorded_at=utc_now()
    )
    routed = route(metadata["manifest"])
    results = {}
    for item in plan.components:
        (component,) = (c for c in routed.components if c.root == item.root)
        # Only owned sources may differ in a component runner. Its evidence still
        # refers to the common derivative, never a separately published archive.
        projected = {**before, **{p: after[p] for p in item.files}}
        data = Measurements()
        if isinstance(item.suite, ReactSeal):
            if boundary_runner is None:
                raise SnapshotCorrupt("No trusted mixed boundary runner.")
            result = boundary_runner(plan, before, after)
            if (
                result.subject != subject
                or result.inventory != plan.digest
                or result.tests != item.suite.test_ids
                or result.edges != plan.edges
                or not re.fullmatch("[a-f0-9]{64}", result.receipt)
            ):
                raise SnapshotCorrupt("Unbound mixed boundary result.")
            results[item.root] = result
            continue
        if item.language == "JAVA":
            pilot, base = _java_inputs(before, item.files, item.suite)
            _, trial = _java_inputs(projected, item.files, item.suite)
            result = _run_regression(worker, pilot, base, trial, identity, data)
        else:
            _, pilot = component_pilot(component, before, item.suite.manifest)
            if isinstance(pilot, ScriptPilot):
                result = _script_regression(
                    worker, pilot, metadata, before, projected, identity, data
                )
            else:
                result = _run_sealed_regression(worker, pilot, before, projected, identity, data)
        if (
            result.execution != "COMPLETED"
            or result.build != "PASSED"
            or result.behavior != "PASSED"
            or result.coverage_reason is not None
            or not result.test_ids
            or not result.evidence_ids
        ):
            raise SnapshotCorrupt("Mixed regression incomplete or failed.")
        if isinstance(pilot, ScriptPilot):
            paths = {f.path for f in routed.files if f.component_root == item.root}
            _check_script_receipts(data, scope, item, paths, before, after, subject)
        results[item.root] = result
    return subject, results


def _script_warnings(component, files, scope, subject):
    from backend.core.workflow import utc_now
    from backend.language_adapters.analysis import _identifier
    from backend.language_adapters.javascript.adapter import analyze_ecmascript
    from backend.language_adapters.python.adapter import analyze_component

    python = component.language == "PYTHON"
    analyze = analyze_component if python else analyze_ecmascript
    rows = {
        path: {
            "id": _identifier("file", subject, path),
            "path": path,
            "sha256": sha256(files[path]).hexdigest(),
            "subject_sha256": subject,
            "is_symlink": False,
            "frozen": False,
            "protected_test": False,
        }
        for path in component.paths
    }
    base = {
        "schema_version": "1.0.0",
        "scope": scope.model_dump(mode="json"),
        "subject_sha256": subject,
        "recorded_at": utc_now(),
    }
    records, _, status, _ = analyze(
        component,
        base=base,
        identify=_identifier,
        files=rows,
        sources=files,
    )
    name = "ruff_finding_count" if python else "eslint_finding_count"
    metrics = [r for r in records if r["kind"] == "Metric" and r["name"] == name]
    if (
        status["parsed_files"] != len(rows)
        or len(metrics) != 1
        or metrics[0]["measurement"] != "MEASURED"
        or metrics[0]["value"] != 0
    ):
        raise SnapshotCorrupt("Mixed preview requires a measured clean profile.")
    return metrics[0]["comparison"]


@dataclass(frozen=True)
class Preview:
    """Internal review artifact only. It cannot satisfy the Gate 2 Result contract."""

    inventory_sha256: str
    subject_sha256: str
    archive_sha256: str
    evidence: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...]
    archive: bytes = field(repr=False)


def script_preview(worker, plan, after, *, actor, scope, selection):
    """Rehearse a single archive for independent script roots without publishing it."""
    from backend.core.workflow import utc_now
    from backend.validation.candidates.analysis import Measurements, measure_security
    from backend.validation.finalize.validation import _archive

    if plan.edges or any(
        item.language not in {"PYTHON", "JAVASCRIPT", "TYPESCRIPT"} for item in plan.components
    ):
        raise SnapshotCorrupt("Unsupported mixed preview boundary.")
    after = dict(after)
    subject, outcomes = regressions(
        worker, plan, after, actor=actor, scope=scope, selection=selection
    )
    metadata = worker.snapshots.describe(actor, scope.version_id)
    with worker.snapshots.engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        _, before = worker.snapshots.verify_files(db, actor, scope.version_id)
    routed = route(metadata["manifest"])
    identity = dict(
        schema_version="1.0.0", scope=scope, subject_sha256=subject, recorded_at=utc_now()
    )
    proofs = []
    covered = set()
    for component in routed.components:
        paths = {f.path for f in routed.files if f.component_root == component.root}
        if not paths or covered.intersection(paths):
            raise SnapshotCorrupt("Ambiguous security scope.")
        covered.update(paths)
        if _script_warnings(component, before, scope, scope.baseline_sha256) != (
            _script_warnings(component, after, scope, subject)
        ):
            raise SnapshotCorrupt("Incomparable quality profiles.")
        scan = measure_security(
            Measurements(),
            metadata,
            {p: before[p] for p in paths},
            {p: after[p] for p in paths},
            identity,
            component.language,
        )
        if (
            scan.execution != "COMPLETED"
            or scan.status != "CLEAN"
            or scan.new_finding_ids
            or not scan.evidence_ids
        ):
            raise SnapshotCorrupt("Mixed security review incomplete.")
        proofs.append(
            (component.root, tuple(outcomes[component.root].evidence_ids), tuple(scan.evidence_ids))
        )
    if covered != set(after) or _digest(after) != subject:
        raise SnapshotCorrupt("Incomplete mixed archive inventory.")
    current = worker.snapshots.describe(actor, scope.version_id)
    if not worker._authorized(actor, scope, current):
        raise SnapshotCorrupt("Mixed consent expired before packaging.")
    with worker.snapshots.engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        _, verified = worker.snapshots.verify_files(db, actor, scope.version_id)
    if _digest(verified) != plan.sources_sha256:
        raise SnapshotCorrupt("Baseline changed during mixed verification.")
    archive = _archive(after)
    return Preview(
        plan.digest, subject, sha256(archive).hexdigest(), tuple(sorted(proofs)), archive
    )
