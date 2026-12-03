"""Read-only F08 approval and F04 evidence adapters for Context Builder."""

from dataclasses import dataclass, field

from pydantic import ValidationError
from sqlalchemy import select

from backend.api.issue_selection import IssueSelections, _passing_baseline
from backend.core.schemas.models import ContractBundle, IssueSelection
from backend.core.schemas.validation import check
from backend.core.workflow import Gate, State
from backend.language_adapters.analysis import analyze_snapshot
from backend.storage.source_snapshots import SnapshotCorrupt, SourceSnapshots
from backend.storage.state_schema import approvals, issue_selections


@dataclass(frozen=True)
class ApprovedSelection:
    bundle: ContractBundle = field(repr=False)
    selection: IssueSelection = field(repr=False)
    sources: dict[str, bytes] = field(repr=False)


def load_approval(
    snapshots: SourceSnapshots, *, actor_id: str, analysis_id: str, selection_id: str
) -> ApprovedSelection:
    selections = IssueSelections(snapshots)
    with snapshots.engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        current, bundle, sources = selections._load(db, actor_id, analysis_id)
        check(current["state"] == State.REFACTORING, "FORBIDDEN_SCOPE", "run_id")
        approved = db.execute(
            select(
                issue_selections.c.snapshot,
                approvals.c.fingerprint,
                approvals.c.id,
            )
            .join(approvals, approvals.c.id == issue_selections.c.approval_id)
            .where(
                issue_selections.c.run_id == bundle.scope.run_id,
                approvals.c.run_id == bundle.scope.run_id,
                approvals.c.actor_id == actor_id,
                approvals.c.gate == Gate.ISSUE_SELECTION,
            )
        ).mappings().one_or_none()
        check(approved is not None, "FORBIDDEN_SCOPE", "selection_id")
        try:
            validated = selections._with_selection(bundle, approved["snapshot"])
        except ValidationError:
            raise SnapshotCorrupt("Stored Gate 1 selection is malformed.") from None
        snapshot = validated.records[-1]
        check(
            isinstance(snapshot, IssueSelection)
            and snapshot.id == selection_id
            and snapshot.actor_id == actor_id
            and snapshot.eligibility == "ELIGIBLE"
            and snapshot.approval_ref == approved["id"]
            and snapshot.fingerprint == approved["fingerprint"],
            "STALE_SELECTION",
            "selection_id",
        )
        try:
            passing = _passing_baseline(
                bundle, current["baseline_receipt"], current["frozen_manifest"], sources
            )
        except (KeyError, TypeError, ValueError):
            raise SnapshotCorrupt("Stored Gate 1 baseline evidence is malformed.") from None
        check(
            passing and passing == snapshot.baseline_test_result_ids,
            "STALE_SELECTION",
            "baseline_test_result_ids",
        )
        return ApprovedSelection(validated, snapshot, sources)


def load_java_symbols(
    snapshots: SourceSnapshots, approval: ApprovedSelection
) -> ContractBundle | None:
    """Rebuild F04 evidence on exactly the source owned by the approved run."""
    scope = approval.bundle.scope
    actor_id = approval.selection.actor_id
    description = snapshots.describe(actor_id, scope.version_id)
    if (
        description["project_id"] != scope.project_id
        or description["manifest_sha256"] != scope.baseline_sha256
    ):
        raise SnapshotCorrupt("The Java analysis source differs from Gate 1.")
    with snapshots.workspace(actor_id, scope.version_id, "candidate") as copy:
        if copy.baseline_sha256 != scope.baseline_sha256:
            raise SnapshotCorrupt("The Java analysis copy differs from Gate 1.")
        result = analyze_snapshot(
            copy.path,
            description["manifest"],
            copy.baseline_sha256,
            scope,
            selected_language=description["selected_language"],
        )
    return result.bundle
