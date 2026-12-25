"""Read the active candidate decisions from the existing F11 retry ledger."""

from dataclasses import dataclass
from hashlib import sha256

from sqlalchemy import inspect, select
from sqlalchemy.engine import Connection

from backend.core.schemas.models import ContractBundle, IssueSelection, ValidationResult
from backend.core.schemas.validation import (
    PatchPolicy,
    canonical_sha256,
    check,
    validate_patch_bundle,
)
from backend.refactoring.patch_manager import PatchDraft
from backend.refactoring.retry.ledger import (
    MAX_ATTEMPTS,
    DraftReceipt,
    RetryResult,
    ValidationReceipt,
    _attempt_log,
    _history,
    _payloads,
    _units,
)
from backend.storage.state_schema import attempts

_TERMINAL = {"APPLICABLE", "UNVERIFIED", "TRANSPORT_UNAVAILABLE"}


@dataclass(frozen=True, repr=False)
class Review:
    id: str
    choices: list[dict[str, str]]
    drafts: dict[str, PatchDraft]
    stages: dict[str, str]

    def outcomes(self, selected, validated):
        """A job is solved only after the selected combination has passed."""
        chosen = {item["job_id"] for item in selected}
        solved = chosen if validated else set()
        rejected = {job for job, stage in self.stages.items() if stage == "REJECTED"}
        all_jobs = set(self.stages)
        check(chosen <= all_jobs and all(self.stages[j] == "APPLICABLE" for j in chosen),
              "STALE_SELECTION", "job_id")
        return {
            "denominator": len(all_jobs),
            "solved": len(solved),
            "rejected": len(rejected),
            "kept_at_v0": len(all_jobs - solved),
            "still_open": len(all_jobs - solved),
            "units": [
                {"job_id": job, "stage": stage, "selected": job in chosen,
                 "solved": job in solved, "kept_at_v0": job not in solved}
                for job, stage in sorted(self.stages.items())
            ],
        }


def review(connection: Connection, bundle: ContractBundle, selection: IssueSelection) -> Review:
    check(inspect(connection).has_table(_history.name), "STALE_SELECTION", "snapshot_id")
    history = connection.execute(
        select(_history, attempts.c.actor_id)
        .join(attempts, attempts.c.id == _history.c.id)
        .where(_history.c.run_id == bundle.scope.run_id,
               attempts.c.run_id == bundle.scope.run_id,
               attempts.c.actor_id == selection.actor_id)
        .order_by(_history.c.number)
    )
    selected = set(selection.selected_finding_ids)
    membership = {}
    if inspect(connection).has_table(_units.name):
        membership = {row.finding_id: row for row in connection.execute(
            select(_units).where(_units.c.run_id == bundle.scope.run_id)
        )}
    if membership:
        check(set(membership) == selected, "STALE_SELECTION", "snapshot_id")
        selected = {item.leader for item in membership.values() if not item.blocked}
        for item in membership.values():
            leader = membership.get(item.leader)
            check(leader is not None and leader.leader == item.leader
                  and leader.job_id == item.job_id and leader.blocked == item.blocked,
                  "STALE_SELECTION", "job_id")
    current = {row.finding_id: row for row in history if row.finding_id in selected}
    check(set(current) == selected, "STALE_SELECTION", "snapshot_id")
    check(len({row.job_id for row in current.values()}) == len(selected),
          "STALE_SELECTION", "snapshot_id")

    jobs, choices, drafts = [], [], {}
    for finding_id, row in sorted(current.items()):
        if membership:
            check(row.job_id == membership[finding_id].job_id, "STALE_SELECTION", "job_id")
        check(row.stage in _TERMINAL or row.stage == "REJECTED" and row.number == MAX_ATTEMPTS,
              "STALE_SELECTION", "snapshot_id")
        job = [finding_id, row.job_id, row.id, row.input_sha256, row.stage]
        if row.stage == "APPLICABLE":
            pick, draft, validation_sha256 = _candidate(connection, bundle, selection, row)
            if membership:
                expected = {m.finding_id for m in membership.values() if m.leader == finding_id}
                check(set(draft.members) == expected and draft.members[0] == finding_id
                      and row.job_id == "job:" + canonical_sha256(
                          ["F15", selection.id, draft.members]),
                      "STALE_SELECTION", "job_id")
            check(pick["patch_id"] not in drafts, "STALE_SELECTION", "patch_id")
            drafts[pick["patch_id"]] = draft
            choices.append(pick)
            job.extend([pick["patch_id"], pick["diff_sha256"], validation_sha256])
        jobs.append(job)
    identity = canonical_sha256([
        "F12-FINAL:review:1", bundle.scope.model_dump(mode="json"),
        selection.id, selection.approval_ref, selection.fingerprint, jobs,
    ])
    stages = {row.job_id: row.stage for row in current.values()}
    stages.update({row.job_id: "CONTEXT_REQUIRED" for row in membership.values() if row.blocked})
    return Review(f"snapshot:{identity}", choices, drafts, stages)


def _candidate(connection, baseline, selection, row):
    payload = connection.execute(
        select(_payloads.c.draft, _payloads.c.validation)
        .where(_payloads.c.id == row.id, _payloads.c.run_id == baseline.scope.run_id)
    ).one_or_none()
    check(payload is not None and payload.validation is not None,
          "STALE_SELECTION", "attempt_id")
    draft = DraftReceipt.model_validate_json(payload.draft)
    receipt = ValidationReceipt.model_validate_json(payload.validation)
    approval = RetryResult(
        row.stage, row.finding_id, (_attempt_log(row),), _receipt=(draft, receipt),
    ).for_final_approval()
    check(approval is not None, "STALE_SELECTION", "attempt_id")
    candidate, diff, _ = approval
    source = draft.candidate
    check(
        row.consumed and draft.attempt.started and draft.attempt.execution_status == "COMPLETED"
        and draft.attempt.id == candidate.attempt_id == row.id
        and draft.attempt.job_id == candidate.job_id == row.job_id
        and draft.attempt.number == row.number
        and candidate.selection_id == source.selection_id == selection.id
        and candidate.id == source.id == row.candidate_id
        and candidate.diff_artifact_id == draft.artifact.id == row.artifact_id
        and candidate.diff_sha256 == source.diff_sha256 == draft.artifact.sha256
        and candidate.model == source.model
        and getattr(candidate, "proposal", None) == getattr(source, "proposal", None)
        and candidate.allowed_paths == source.allowed_paths
        and candidate.changed_files == source.changed_files,
        "STALE_SELECTION", "attempt_id",
    )
    bundle = validate_patch_bundle(receipt.bundle, patch_policy=PatchPolicy(
        baseline.scope, tuple(source.allowed_paths), tuple(baseline.files),
        tuple(baseline.test_suites),
    ))
    results = [item for item in bundle.records if isinstance(item, ValidationResult)
               and item.id in candidate.validation_ids and item.validation_scope == "CANDIDATE"]
    check(len(results) == 1, "VALIDATION_FAILED", "validation_ids")
    validation = results[0]
    manifest = receipt.payloads.get(validation.workspace_manifest_artifact_id)
    check(
        validation.execution_status == "COMPLETED" and validation.build_status == "PASSED"
        and validation.behavior_status == "PASSED" and validation.quality_outcome == "IMPROVED"
        and validation.security_status in {"CLEAN", "FINDINGS"}
        and manifest is not None and sha256(manifest).hexdigest() == validation.subject_sha256,
        "VALIDATION_FAILED", "validation_ids",
    )
    return {
        "patch_id": candidate.id, "job_id": row.job_id, "attempt_id": row.id,
        "diff_sha256": sha256(diff).hexdigest(),
    }, draft.as_draft(), sha256(payload.validation).hexdigest()
