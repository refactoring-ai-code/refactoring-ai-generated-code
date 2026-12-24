"""Durable owner-bound approval, claim and publication transactions."""

import json
from hashlib import sha256
from time import time
from typing import Annotated, Literal
from uuid import uuid4

import rfc8785
from pydantic import Field
from sqlalchemy import Column, Float, ForeignKey, LargeBinary, MetaData, String, Table, select

from backend.api.issue_selection import IssueSelections
from backend.core.schemas.models import ContractModel, Identifier, Scope, Sha256
from backend.core.schemas.validation import canonical_sha256, check
from backend.core.workflow import (
    Gate,
    Mutation,
    State,
    _apply_transition,
    record_gate_approval,
    utc_now,
)
from backend.refactoring.retry.ledger import _units
from backend.storage.database import state_write
from backend.storage.source_snapshots import SnapshotUnavailable
from backend.storage.state_schema import approvals, issue_selections
from backend.validation.candidates.profiles import resolve_profile

from .authority import review
from .validation import CombinedValidator, Result

# Like the retry payload store, this additive, feature-owned table follows
# Gate 1 retention through its cascading foreign key. Gate audit rows survive.
_metadata = MetaData()
_finalizations = Table(
    "genesis_patch_finalizations", _metadata,
    Column("run_id", ForeignKey(issue_selections.c.run_id, ondelete="CASCADE"), primary_key=True),
    Column("approval_id", ForeignKey(approvals.c.id), nullable=False, unique=True),
    Column("key_sha256", String(64), nullable=False),
    Column("request_sha256", String(64), nullable=False),
    Column("lease", String),
    Column("lease_until", Float, nullable=False),
    Column("receipt", LargeBinary),
    Column("evidence", LargeBinary),
    Column("archive_sha256", String(64)),
    Column("archive", LargeBinary),
)
_LEASE_SECONDS = 1200


class PatchChoice(ContractModel):
    patch_id: Identifier
    job_id: Identifier
    attempt_id: Identifier
    diff_sha256: Sha256


class ApprovalRequest(ContractModel):
    schema_version: Literal["1.0.0"]
    scope: Scope
    snapshot_id: Identifier
    selected: Annotated[list[PatchChoice], Field(min_length=1, max_length=256)]


def initialize_finalizations(engine) -> None:
    with state_write(engine) as db:
        _metadata.create_all(db)


class PatchFinalizations:
    def __init__(self, validator: CombinedValidator):
        self.validator = validator
        self.snapshots = validator.worker.snapshots
        self.issues = IssueSelections(self.snapshots)

    def _load(self, db, actor, analysis_id):
        run, baseline, sources = self.issues._load(db, actor, analysis_id)
        identifier = baseline.scope.run_id
        stored = db.execute(
            select(issue_selections.c.snapshot, approvals.c.id, approvals.c.fingerprint)
            .join(approvals, approvals.c.id == issue_selections.c.approval_id)
            .where(issue_selections.c.run_id == identifier, approvals.c.run_id == identifier,
                   approvals.c.actor_id == actor, approvals.c.gate == Gate.ISSUE_SELECTION),
        ).one_or_none()
        check(stored is not None, "STALE_SELECTION", "snapshot_id")
        baseline = self.issues._with_selection(baseline, stored.snapshot)
        selection = baseline.records[-1]
        check(selection.approval_ref == stored.id and selection.fingerprint == stored.fingerprint
              and selection.actor_id == actor and selection.eligibility == "ELIGIBLE",
              "STALE_SELECTION", "snapshot_id")
        return run, baseline, selection, sources

    def _decision(self, db, run_id, actor):
        return db.execute(
            select(_finalizations.c.approval_id, _finalizations.c.key_sha256,
                   _finalizations.c.request_sha256, _finalizations.c.lease,
                   _finalizations.c.lease_until, _finalizations.c.receipt)
            .join(approvals, approvals.c.id == _finalizations.c.approval_id)
            .where(_finalizations.c.run_id == run_id, approvals.c.run_id == run_id,
                   approvals.c.actor_id == actor, approvals.c.gate == Gate.PATCH_APPROVAL,
                   approvals.c.fingerprint == _finalizations.c.request_sha256),
        ).one_or_none()

    def unit_outcomes(self, actor: str, analysis_id: str) -> bytes:
        """Recompute the owner's unit counts against the current ledger and decision."""
        with self.snapshots.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            run, baseline, selection, _ = self._load(db, actor, analysis_id)
            if not db.scalar(select(_units.c.job_id).where(
                _units.c.run_id == baseline.scope.run_id,
            ).limit(1)):
                raise SnapshotUnavailable("No unit evidence for this run.")
            snapshot = review(db, baseline, selection)
            decision = self._decision(db, baseline.scope.run_id, actor)
            selected, validated = [], False
            if decision and decision.receipt:
                receipt = json.loads(decision.receipt)
                check(receipt["snapshot_id"] == snapshot.id, "STALE_SELECTION", "snapshot_id")
                selected = receipt["selected"]
                validated = (receipt["verdict"] == "VALIDATED"
                             and run["state"] in {State.FINALIZED, State.REPORT_READY})
            return rfc8785.dumps({
                "schema_version": "1.0.0", "scope": baseline.scope.model_dump(mode="json"),
                "snapshot_id": snapshot.id, "state": run["state"],
                **snapshot.outcomes(selected, validated),
            })

    def current(self, actor: str, analysis_id: str) -> bytes:
        with self.snapshots.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            run, baseline, selection, _ = self._load(db, actor, analysis_id)
            if decision := self._decision(db, baseline.scope.run_id, actor):
                check(run["state"] in {State.COMBINED_VALIDATION, State.FINALIZED,
                                       State.REPORT_READY, State.UNVERIFIED, State.MERGE_CONFLICT},
                      "STALE_SELECTION", "snapshot_id")
                return decision.receipt or self._pending(baseline.scope, decision.approval_id)
            self._awaiting(run)
            snapshot = review(db, baseline, selection)
            return rfc8785.dumps({
                "schema_version": "1.0.0", "scope": baseline.scope.model_dump(mode="json"),
                "state": run["state"], "review_ready": True, "snapshot_id": snapshot.id,
                "choices": snapshot.choices,
            })

    @staticmethod
    def _awaiting(run):
        check(run["state"] in {State.REFACTORING, State.VALIDATING_CANDIDATES,
                               State.AWAITING_PATCH_APPROVAL}, "STALE_SELECTION", "snapshot_id")

    @staticmethod
    def _pending(scope, approval_id):
        return rfc8785.dumps({
            "schema_version": "1.0.0", "approval_id": approval_id,
            "scope": scope.model_dump(mode="json"), "state": "COMBINED_VALIDATION",
            "verdict": "PENDING",
        })

    def approve(self, analysis_id: str, request: ApprovalRequest, mutation: Mutation) -> bytes:
        actor = mutation.actor_id
        metadata = self.snapshots.describe(actor, request.scope.version_id)
        selected = sorted((item.model_dump(mode="json") for item in request.selected),
                          key=lambda item: item["patch_id"])
        check(len({item["patch_id"] for item in selected}) == len(selected),
              "INVALID_CONTRACT", "selected")
        payload = request.model_dump(mode="json")
        payload["selected"] = selected
        request_hash = canonical_sha256(payload)
        key = sha256(mutation.idempotency_key.encode("ascii")).hexdigest()
        token = uuid4().hex
        with state_write(self.snapshots.engine) as db:
            run, baseline, selection, sources = self._load(db, actor, analysis_id)
            scope = baseline.scope
            check(scope == request.scope, "SCOPE_MISMATCH", "scope")
            decision = self._decision(db, scope.run_id, actor)
            if decision is not None:
                check((decision.key_sha256, decision.request_sha256) == (key, request_hash),
                      "STALE_SELECTION", "snapshot_id")
                if decision.receipt is not None:
                    check(run["state"] in {State.FINALIZED, State.REPORT_READY, State.UNVERIFIED,
                                          State.MERGE_CONFLICT}, "STALE_SELECTION", "snapshot_id")
                    return decision.receipt
                check(run["state"] == State.COMBINED_VALIDATION, "STALE_SELECTION", "snapshot_id")
                if decision.lease_until > time():
                    return self._pending(scope, decision.approval_id)
            else:
                self._awaiting(run)
            snapshot = review(db, baseline, selection)
            check(snapshot.id == request.snapshot_id, "STALE_SELECTION", "snapshot_id")
            choices = {item["patch_id"]: item for item in snapshot.choices}
            check(all(choices.get(item["patch_id"]) == item for item in selected),
                  "STALE_SELECTION", "selected")
            pilot = resolve_profile(
                metadata, sources, run["frozen_manifest"], baseline.test_suites,
            )
            drafts = tuple(snapshot.drafts[item["patch_id"]] for item in selected)
            if decision is None:
                approval_id = f"approval:{uuid4().hex}"
                state = State(run["state"])
                for before, after in (
                    (State.REFACTORING, State.VALIDATING_CANDIDATES),
                    (State.VALIDATING_CANDIDATES, State.AWAITING_PATCH_APPROVAL),
                ):
                    if state == before:
                        _apply_transition(db, scope.run_id, before, after, actor, utc_now())
                        state = after
                record_gate_approval(db, scope.run_id, Gate.PATCH_APPROVAL, approval_id,
                                     request_hash, mutation)
                db.execute(_finalizations.insert().values(
                    run_id=scope.run_id, approval_id=approval_id, key_sha256=key,
                    request_sha256=request_hash, lease=token, lease_until=time() + _LEASE_SECONDS,
                ))
            else:
                approval_id = decision.approval_id
                db.execute(_finalizations.update().where(_finalizations.c.run_id == scope.run_id)
                           .values(lease=token, lease_until=time() + _LEASE_SECONDS))

        result = self.validator.validate(actor, baseline, drafts, pilot)
        return self._publish(actor, analysis_id, approval_id, token, request.snapshot_id, selected,
                             result)

    def _publish(
        self, actor, analysis_id, approval_id, token, snapshot_id, selected, result: Result,
    ):
        digest = sha256(result.archive).hexdigest() if result.archive is not None else None
        with state_write(self.snapshots.engine) as db:
            run, baseline, selection, _ = self._load(db, actor, analysis_id)
            scope = baseline.scope
            decision = self._decision(db, scope.run_id, actor)
            check(decision is not None and decision.approval_id == approval_id,
                  "STALE_SELECTION", "snapshot_id")
            if decision.receipt is not None:
                return decision.receipt
            check(run["state"] == State.COMBINED_VALIDATION, "STALE_SELECTION", "snapshot_id")
            if decision.lease != token:
                return self._pending(scope, approval_id)
            snapshot = review(db, baseline, selection)
            check(snapshot.id == snapshot_id, "STALE_SELECTION", "snapshot_id")
            check((result.state == State.FINALIZED) == (digest is not None),
                  "VALIDATION_FAILED", "artifact")
            proof = result.evidence
            if proof and any(item.members for item in snapshot.drafts.values()):
                proof = {**proof, "unit_outcomes": snapshot.outcomes(
                    selected, result.state == State.FINALIZED,
                )}
            receipt = rfc8785.dumps({
                "schema_version": "1.0.0", "scope": scope.model_dump(mode="json"),
                "approval_id": approval_id, "snapshot_id": snapshot_id, "selected": selected,
                "state": result.state, "verdict": result.verdict, "reasons": list(result.reasons),
                "combined_validation": proof["validation"] if proof else None,
                "artifact_id": f"artifact:{digest}" if digest else None,
            })
            db.execute(
                _finalizations.update().where(_finalizations.c.run_id == scope.run_id).values(
                    receipt=receipt, evidence=rfc8785.dumps(proof) if proof else None,
                    archive_sha256=digest, archive=result.archive, lease=None, lease_until=0,
                )
            )
            _apply_transition(db, scope.run_id, State.COMBINED_VALIDATION, result.state, actor,
                              utc_now())
        return receipt

    def download(self, actor: str, analysis_id: str, artifact_id: str) -> tuple[str, bytes]:
        with self.snapshots.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            run, baseline, _, _ = self._load(db, actor, analysis_id)
            run_id = baseline.scope.run_id
            if run["state"] not in {State.FINALIZED, State.REPORT_READY}:
                raise SnapshotUnavailable()
            decision = self._decision(db, run_id, actor)
            if decision is None or decision.receipt is None:
                raise SnapshotUnavailable()
            stored = db.execute(
                select(_finalizations.c.archive_sha256, _finalizations.c.archive)
                .where(_finalizations.c.run_id == run_id)
            ).one()
            if stored.archive is None or artifact_id != f"artifact:{stored.archive_sha256}":
                raise SnapshotUnavailable()
            check(sha256(stored.archive).hexdigest() == stored.archive_sha256,
                  "VALIDATION_FAILED", "artifact_id")
            return stored.archive_sha256, stored.archive
