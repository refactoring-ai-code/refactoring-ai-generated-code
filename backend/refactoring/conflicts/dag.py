"""Build a deterministic task DAG from a single authorized Gate 1 selection."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256

from backend.core.schemas.models import ContractBundle, Evidence, IssueSelection, SourceLocation
from backend.core.schemas.validation import canonical_sha256, check
from backend.refactoring.context.budget import TokenMeasure
from backend.refactoring.context.builder import ContextResult, assemble_context
from backend.refactoring.context.gate1 import ApprovedSelection
from backend.refactoring.context.graph import SymbolIndex

from .footprint import Footprint, context_footprint


@dataclass(frozen=True, slots=True)
class Job:
    id: str
    finding_id: str
    input_sha256: str
    requires: tuple[str, ...]
    ordered_after: tuple[str, ...]
    read_paths: tuple[str, ...] = field(repr=False)
    write_paths: tuple[str, ...] = field(repr=False)
    masked_payload: bytes | None = field(repr=False)
    unit: SourceLocation | None = field(default=None, repr=False)
    members: tuple[str, ...] = ()
    target_symbol_id: str | None = None
    tool_fix: bool = False
    expression: bool = False
    multi_catalog: ContractBundle | None = field(default=None, repr=False, compare=False)


@dataclass(frozen=True, slots=True, repr=False)
class TaskDAG:
    jobs: tuple[Job, ...]
    actor_id: str
    analysis_id: str
    selection_id: str
    approval_ref: str
    selection_fingerprint: str
    scope_sha256: str
    run_id: str
    version_id: str
    baseline_sha256: str


def _job(
    context: ContextResult,
    footprint: Footprint,
    selection: IssueSelection,
    requires: tuple[str, ...],
    ordered_after: tuple[str, ...],
) -> Job:
    package = context.package
    job_id = "job:" + canonical_sha256(
        [package.scope.run_id, selection.id, package.target_finding_id]
    )
    payload = context.masked_payload if footprint.known else None
    layout = {
        "read": [file.model_dump(mode="json") for file in context.read_files],
        "write": [file.model_dump(mode="json") for file in context.write_files],
        "related_reads": sorted(footprint.reads),
        "related_writes": sorted(footprint.writes),
        "contracts": [list(contract) for contract in sorted(footprint.contracts)],
        "known": footprint.known,
    }
    input_sha256 = canonical_sha256(
        {
            "version": "F09-SCHED:1",
            "job_id": job_id,
            "approval_ref": selection.approval_ref,
            "selection_sha256": selection.fingerprint,
            "context": package.model_dump(mode="json", exclude={"id", "recorded_at"}),
            "masked_payload_sha256": None if payload is None else sha256(payload).hexdigest(),
            "layout": layout,
            "requires": list(requires),
            "ordered_after": list(ordered_after),
        }
    )
    return Job(
        job_id,
        package.target_finding_id,
        input_sha256,
        requires,
        ordered_after,
        tuple(file.path for file in context.read_files),
        tuple(file.path for file in context.write_files),
        payload,
    )


def build_approved_dag(
    approval: ApprovedSelection,
    java: ContractBundle | None,
    *,
    max_tokens: int,
    measure_tokens: TokenMeasure | None = None,
    effect_evidence_ids: Mapping[str, str] | None = None,
    prerequisites: Mapping[str, Iterable[str]] | None = None,
    unit_scoped: bool = False,
) -> TaskDAG:
    """Trusted entry point when independently reviewed effect evidence is available."""
    selection = approval.selection
    targets = tuple(selection.selected_finding_ids)
    target_set = set(targets)
    check(bool(targets) and len(target_set) == len(targets), field="selected_finding_ids")
    prerequisites = prerequisites or {}
    effect_evidence_ids = effect_evidence_ids or {}
    check(
        set(prerequisites) | set(effect_evidence_ids) <= target_set,
        "FORBIDDEN_SCOPE",
        "target_finding_id",
    )
    required = {target: tuple(sorted(set(prerequisites.get(target, ())))) for target in targets}
    check(
        all(target_set.issuperset(needs) for needs in required.values()),
        "FORBIDDEN_SCOPE",
        "prerequisites",
    )
    try:
        order = tuple(TopologicalSorter(required).static_order())
    except CycleError:
        raise ValueError("Refactoring task prerequisites contain a cycle.") from None

    jobs: list[Job] = []
    groups = {}
    earlier: list[tuple[Job, Footprint]] = []
    for finding_id in order:
        context = assemble_context(
            approval,
            java,
            finding_id=finding_id,
            max_tokens=max_tokens,
            measure_tokens=measure_tokens,
            effect_evidence_id=effect_evidence_ids.get(finding_id),
        )
        footprint = context_footprint(context)
        if unit_scoped:
            # This entry point has no inter-finding prerequisites. Never silently
            # collapse a dependency into its own parent.
            check(not prerequisites, field="prerequisites")
            index = SymbolIndex(context.catalog)
            symbol = index.symbols.get(context.package.target_symbol_id)
            location = index.locations[symbol.location_id] if symbol else None
            key = finding_id if location is None else (
                location.file_id, location.file_sha256, location.start_line,
                location.start_column, location.end_line, location.end_column,
            )
            groups.setdefault(key, []).append((context, footprint, location))
            continue
        ordered_after = tuple(
            job.finding_id for job, previous in earlier if footprint.conflicts_with(previous)
        )
        job = _job(context, footprint, selection, required[finding_id], ordered_after)
        jobs.append(job)
        earlier.append((job, footprint))

    for group in groups.values():
        context, _, location = group[0]
        footprints = [f for _, f, _ in group]
        footprint = Footprint(
            frozenset().union(*(f.reads for f in footprints)),
            frozenset().union(*(f.writes for f in footprints)),
            frozenset().union(*(f.contracts for f in footprints)),
            bool(location) and all(f.known for f in footprints),
        )
        edges = tuple(j.finding_id for j, f in earlier if footprint.conflicts_with(f))
        parts = [_job(c, f, selection, (), edges) for c, f, _ in group]
        members = tuple(p.finding_id for p in parts)
        payload = None
        # Unknown file-wide relationships serialize all peers. The exact target
        # still needs complete context, including independent effect evidence.
        if location and all(c.masked_payload for c, _, _ in group):
            payload = b"[" + b",".join(c.masked_payload for c, _, _ in group) + b"]"
        finding = next(r for r in approval.bundle.records if r.id == members[0])
        tool_fix = (len(members) == 1 and not location and finding.rule_id == "F401"
                    and finding.tool.tool_id == "ruff" and finding.tool.version == "0.17.4"
                    and len(finding.location_ids) == 1)
        multi = None
        if not location and len(members) == 1 and len(finding.location_ids) > 1:
            index = SymbolIndex(context.catalog)
            ids = {index.locations[key].symbol_id for key in finding.location_ids}
            if None not in ids and 1 < len(ids) <= 6:
                focused = [assemble_context(
                    approval, java, finding_id=finding.id, max_tokens=max_tokens,
                    measure_tokens=measure_tokens, effect_evidence_id=effect_evidence_ids.get(
                        finding.id), focus=symbol_id,
                ) for symbol_id in sorted(ids)]
                if all(c.masked_payload for c in focused):
                    payload = b"[" + b",".join(c.masked_payload for c in focused) + b"]"
                    multi = context.catalog
        expression = False
        if (not location and len(members) == len(finding.location_ids) == 1
                and finding.rule_id == "E712" and finding.tool.tool_id == "ruff"):
            proof = next((r for r in context.catalog.records
                          if r.id == effect_evidence_ids.get(finding.id)), None)
            loc = SymbolIndex(context.catalog).locations[finding.location_ids[0]]
            if (loc.path.endswith(".py") and loc.resolution == "RESOLVED"
                    and isinstance(proof, Evidence) and proof.producer_kind == "HUMAN"
                    and proof.verification == "VERIFIED" and loc.id in proof.location_ids
                    and proof.redaction in {"MASKED", "NO_SENSITIVE_CONTENT"}
                    and proof.subject_sha256 == approval.bundle.scope.baseline_sha256):
                expression = True
                payload = canonical_sha256(proof.model_dump(mode="json")).encode()
        if tool_fix:
            payload = b'{"tool":"ruff","rule":"F401"}'
        job = replace(
            parts[0], unit=location, members=members, masked_payload=payload,
            target_symbol_id=context.package.target_symbol_id, tool_fix=tool_fix,
            multi_catalog=multi, expression=expression,
            id="job:" + canonical_sha256(["F15", selection.id, members]),
            input_sha256=canonical_sha256([
                "F15", [p.input_sha256 for p in parts],
                *([sha256(payload).hexdigest()] if multi or tool_fix or expression else []),
                location.model_dump(mode="json", exclude={"recorded_at"}) if location else None,
            ]),
            read_paths=tuple(sorted({path for p in parts for path in p.read_paths})),
            write_paths=tuple(sorted({path for p in parts for path in p.write_paths})),
        )
        jobs.append(job)
        earlier.append((job, footprint))

    scope = approval.bundle.scope
    return TaskDAG(
        tuple(jobs),
        selection.actor_id,
        scope.analysis_id,
        selection.id,
        selection.approval_ref,
        selection.fingerprint,
        canonical_sha256(scope.model_dump(mode="json")),
        scope.run_id,
        scope.version_id,
        scope.baseline_sha256,
    )
