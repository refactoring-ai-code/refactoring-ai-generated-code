"""SQLite reservation, transport history, and retention-bound candidate artifacts."""

from dataclasses import dataclass, field
from hashlib import sha256
from time import time
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    select,
)
from sqlalchemy.engine import Connection, Engine

from backend.core.schemas.models import Artifact, Attempt, ContractBundle, PatchCandidate
from backend.core.schemas.patch_jobs import Generated, Proposal, ToolBundle, ToolCandidate
from backend.core.schemas.validation import check
from backend.core.workflow import State, utc_now
from backend.refactoring.conflicts.dag import Job, TaskDAG
from backend.refactoring.patch_manager import PatchDraft
from backend.storage.database import state_write
from backend.storage.input_schema import snapshots
from backend.storage.state_schema import attempts, issue_selections, runs

from .feedback import Feedback, GenerationAttempt, TransportFailure

MAX_ATTEMPTS = 3
MAX_DELIVERIES = 3
LEASE_SECONDS = 90
_OPEN = {"READY", "GENERATING", "VALIDATING"}

# The retry worker owns these additive tables in the existing state database.
_metadata = MetaData()
_units = Table(
    "genesis_retry_units", _metadata,
    Column("run_id", ForeignKey(issue_selections.c.run_id, ondelete="CASCADE"),
           primary_key=True),
    Column("finding_id", String, primary_key=True),
    Column("job_id", String, nullable=False),
    Column("leader", String, nullable=False),
    Column("input_sha256", String, nullable=False),
    Column("blocked", Boolean, nullable=False),
)
_history = Table(
    "genesis_retry_attempts", _metadata,
    Column("id", ForeignKey(attempts.c.id), primary_key=True),
    Column("run_id", ForeignKey(runs.c.id), nullable=False),
    Column("finding_id", String, nullable=False),
    Column("job_id", String, nullable=False),
    Column("input_sha256", String(64), nullable=False),
    Column("number", Integer, nullable=False),
    Column("stage", String, nullable=False),
    Column("consumed", Boolean, nullable=False),
    Column("feedback", JSON(none_as_null=True)),
    Column("candidate_id", String),
    Column("artifact_id", String),
    Column("transport", JSON, nullable=False),
    Column("retry_at", Float, nullable=False),
    Column("lease", String),
    Column("lease_until", Float, nullable=False),
    UniqueConstraint("run_id", "finding_id", "number"),
    CheckConstraint("number BETWEEN 1 AND 3"),
)
_payloads = Table(
    "genesis_retry_candidate_payloads", _metadata,
    Column("id", ForeignKey(_history.c.id), primary_key=True),
    # The existing intake purge deletes this parent. Audit metadata has no payload FK.
    Column("run_id", ForeignKey(issue_selections.c.run_id, ondelete="CASCADE"),
           index=True, nullable=False),
    Column("draft", LargeBinary, nullable=False),
    Column("validation", LargeBinary),
)


class DraftReceipt(BaseModel):
    model_config = ConfigDict(
        ser_json_bytes="base64", val_json_bytes="base64", hide_input_in_errors=True,
    )

    candidate: ToolCandidate | PatchCandidate
    attempt: Attempt
    artifact: Artifact
    diff: bytes = Field(repr=False)
    prompt_tokens: int
    completion_tokens: int
    response_sha256: str
    members: tuple[str, ...] = ()
    proposal: Proposal | None = None

    @model_validator(mode="after")
    def bind_proposal(self):
        job = self.proposal
        if isinstance(self.candidate, ToolCandidate):
            if (job != self.candidate.proposal
                    or self.members != (self.candidate.target_finding_id,)
                    or self.prompt_tokens or self.completion_tokens
                    or self.candidate.diff_sha256 != sha256(self.diff).hexdigest()):
                raise ValueError("Invalid tool receipt.")
            return self
        if job is None:
            return self  # Legacy drafts remain readable.
        patch = self.candidate
        if (job.scope != patch.scope or job.selection_id != patch.selection_id
                or job.job_id != patch.job_id or job.finding_ids != sorted(self.members)
                or not isinstance(job.origin, Generated) or job.origin.model != patch.model
                or job.diff_sha256 != patch.diff_sha256
                or job.diff_sha256 != sha256(self.diff).hexdigest()
                or (job.targets[0].symbol_id is None and (
                    len(job.targets) != 1 or len(self.members) != 1
                    or not job.targets[0].path.endswith(".py")
                ))
                or {(target.path, target.file_sha256) for target in job.targets}
                != {(item.path, item.before_sha256) for item in patch.changed_files}):
            raise ValueError("Incompatible model job receipt.")
        return self

    @classmethod
    def from_draft(cls, draft: PatchDraft):
        return cls(**{name: getattr(draft, name) for name in cls.model_fields})

    def as_draft(self) -> PatchDraft:
        return PatchDraft(
            self.candidate, self.attempt, self.artifact, self.diff,
            "Candidate generated for the approved quality target.",
            self.prompt_tokens, self.completion_tokens, self.response_sha256,
            self.members, self.proposal,
        )


class ValidationReceipt(BaseModel):
    model_config = ConfigDict(
        ser_json_bytes="base64", val_json_bytes="base64", hide_input_in_errors=True,
    )

    bundle: ToolBundle | ContractBundle = Field(repr=False)
    payloads: dict[str, bytes] = Field(repr=False)


@dataclass(frozen=True, slots=True)
class Reservation:
    attempt: GenerationAttempt
    token: str
    draft: PatchDraft | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class AttemptLog:
    attempt: Attempt
    status: str
    feedback: Feedback | None
    candidate_id: str | None
    transport: tuple[TransportFailure, ...]


@dataclass(frozen=True, slots=True)
class RetryResult:
    status: str
    target_finding_id: str
    history: tuple[AttemptLog, ...]
    retry_at: float | None = None
    # Patch bytes and evidence are accessible only for a current, verified result.
    _receipt: tuple[DraftReceipt, ValidationReceipt] | None = field(default=None, repr=False)

    def for_final_approval(self) -> tuple[PatchCandidate, bytes, ValidationReceipt] | None:
        if self.status != "APPLICABLE" or self._receipt is None:
            return None
        draft, receipt = self._receipt
        candidate = next(
            (record for record in receipt.bundle.records
             if isinstance(record, PatchCandidate) and record.id == draft.candidate.id),
            None,
        )
        if (
            candidate is None or not self.history
            or candidate.attempt_id != self.history[-1].attempt.id
            or candidate.target_finding_id != self.target_finding_id
            or candidate.applicability != "APPLICABLE" or candidate.behavior_status != "PASSED"
            or candidate.diff_sha256 != sha256(draft.diff).hexdigest()
        ):
            return None
        return candidate, draft.diff, receipt


def _feedback(row) -> Feedback | None:
    return Feedback.model_validate(row.feedback) if row.feedback is not None else None


def _attempt_log(row) -> AttemptLog:
    previous = _feedback(row)
    if row.stage == "APPLICABLE":
        execution = "COMPLETED"
    elif row.stage == "REJECTED":
        execution = "FAILED"
    elif row.stage == "TRANSPORT_UNAVAILABLE":
        execution = "UNAVAILABLE"
    else:
        execution = "INCOMPLETE" if row.consumed else "NOT_RUN"
    reasons = previous.reasons if previous else ()
    kind = None
    if row.stage == "REJECTED":
        kind = (
            "COMPILATION_FAILURE" if "BUILD_FAILED" in reasons else
            "TEST_FAILURE" if "REGRESSION" in reasons else
            "SECURITY_REJECTION" if "NEW_SECURITY_FINDINGS" in reasons else "CONTRACT_REJECTION"
        )
    elif row.stage == "TRANSPORT_UNAVAILABLE":
        kind = "PROVIDER_ERROR"
    elif row.stage == "UNVERIFIED":
        kind = "ENVIRONMENT_BLOCKER"
    attempt = Attempt(
        id=row.id, job_id=row.job_id, number=row.number, started=row.consumed,
        execution_status=execution, reason=reasons[0] if reasons else None,
        failure_kind=kind, evidence_ids=list(previous.evidence_ids) if previous else [],
        artifact_ids=[row.artifact_id] if row.artifact_id is not None else [],
    )
    return AttemptLog(attempt, row.stage, previous, row.candidate_id,
                      tuple(TransportFailure.model_validate(item) for item in row.transport))


class RetryLedger:
    """Serialize claims through the same transaction helper used by workflow jobs."""

    def __init__(self, engine: Engine):
        self.engine = engine
        with state_write(engine) as db:
            _metadata.create_all(db)

    def bind_units(self, plan: TaskDAG) -> None:
        """Freeze membership even for jobs without enough context for an attempt."""
        expected = {
            member: (job.id, job.finding_id, job.input_sha256, job.masked_payload is None)
            for job in plan.jobs for member in job.members
        }
        check(len(expected) == sum(len(job.members) for job in plan.jobs),
              "STALE_SELECTION", "job_id")
        with state_write(self.engine) as db:
            check(self._live(db, plan), "STALE_SELECTION", "selection_id")
            current = {
                r.finding_id: (r.job_id, r.leader, r.input_sha256, r.blocked)
                for r in db.execute(select(_units).where(_units.c.run_id == plan.run_id))
            }
            if current:
                check(current == expected, "STALE_SELECTION", "job_id")
                return
            check(not db.scalar(select(_history.c.id).where(_history.c.run_id == plan.run_id)),
                  "STALE_SELECTION", "job_id")
            for member, (job, leader, digest, blocked) in expected.items():
                db.execute(_units.insert().values(
                    run_id=plan.run_id, finding_id=member, job_id=job,
                    leader=leader, input_sha256=digest, blocked=blocked,
                ))

    @staticmethod
    def _live(db: Connection, plan: TaskDAG) -> bool:
        return db.scalar(
            select(runs.c.id)
            .join(issue_selections, issue_selections.c.run_id == runs.c.id)
            .join(snapshots, snapshots.c.version_id == runs.c.v0_id)
            .where(
                runs.c.id == plan.run_id, runs.c.actor_id == plan.actor_id,
                runs.c.v0_id == plan.version_id, runs.c.analysis_id == plan.analysis_id,
                runs.c.state == State.REFACTORING,
                issue_selections.c.approval_id == plan.approval_ref,
                snapshots.c.expires_at > utc_now(), snapshots.c.purged_at.is_(None),
            )
        ) == plan.run_id

    @staticmethod
    def _rows(db, plan, job, fingerprint):
        rows = db.execute(
            select(_history).where(
                _history.c.run_id == plan.run_id, _history.c.finding_id == job.finding_id,
            ).order_by(_history.c.number)
        ).all()
        check(
            all(row.input_sha256 == fingerprint and row.job_id == job.id for row in rows),
            "STALE_SELECTION", "job_id",
        )
        return rows

    def claim(self, plan: TaskDAG, job: Job, fingerprint: str) -> Reservation | None:
        with state_write(self.engine) as db:
            if not self._live(db, plan):
                return None
            rows = self._rows(db, plan, job, fingerprint)
            latest = rows[-1] if rows else None
            now = time()
            token = uuid4().hex
            if latest and latest.stage in _OPEN:
                if latest.lease_until > now or latest.retry_at > now:
                    return None
                if latest.stage == "GENERATING":
                    # The provider may already have returned a proposal. Do not send it again.
                    self._finish(db, latest.id, "UNVERIFIED",
                                 Feedback(reasons=("GENERATION_INTERRUPTED",)), consumed=True)
                    return None
                draft = None
                if latest.stage == "VALIDATING":
                    raw = db.scalar(select(_payloads.c.draft).where(_payloads.c.id == latest.id))
                    draft = DraftReceipt.model_validate_json(raw).as_draft()
                db.execute(_history.update().where(_history.c.id == latest.id).values(
                    lease=token, lease_until=now + LEASE_SECONDS,
                ))
                previous = _feedback(rows[-2]) if len(rows) > 1 else None
                return Reservation(GenerationAttempt(latest.id, latest.number, previous),
                                   token, draft)
            if latest and (latest.stage != "REJECTED" or latest.number == MAX_ATTEMPTS):
                return None
            number = len(rows) + 1
            identifier = f"attempt:{uuid4().hex}"
            db.execute(attempts.insert().values(
                id=identifier, run_id=plan.run_id, actor_id=plan.actor_id, created_at=utc_now(),
            ))
            db.execute(_history.insert().values(
                id=identifier, run_id=plan.run_id, finding_id=job.finding_id, job_id=job.id,
                input_sha256=fingerprint, number=number, stage="READY", consumed=False,
                transport=[], retry_at=0, lease=token, lease_until=now + LEASE_SECONDS,
            ))
            previous = _feedback(latest) if latest else None
            return Reservation(GenerationAttempt(identifier, number, previous), token)

    @staticmethod
    def _owned(db, slot):
        return db.execute(select(_history).where(
            _history.c.id == slot.attempt.id, _history.c.lease == slot.token,
        )).one_or_none()

    def renew(self, plan: TaskDAG, slot: Reservation) -> bool:
        with state_write(self.engine) as db:
            row = self._owned(db, slot)
            if row is None or not self._live(db, plan):
                return False
            db.execute(_history.update().where(_history.c.id == row.id).values(
                lease_until=time() + LEASE_SECONDS,
            ))
            return True

    def release(self, slot: Reservation) -> None:
        with state_write(self.engine) as db:
            if row := self._owned(db, slot):
                db.execute(_history.update().where(_history.c.id == row.id).values(
                    lease=None, lease_until=0,
                ))

    def dispatch(self, plan: TaskDAG, slot: Reservation) -> None:
        with state_write(self.engine) as db:
            row = self._owned(db, slot)
            check(row is not None and row.stage == "READY" and self._live(db, plan),
                  "STALE_SELECTION", "job_id")
            db.execute(_history.update().where(_history.c.id == row.id).values(stage="GENERATING"))

    def stage(self, plan: TaskDAG, slot: Reservation, draft: PatchDraft) -> bool:
        payload = DraftReceipt.from_draft(draft).model_dump_json().encode()
        with state_write(self.engine) as db:
            row = self._owned(db, slot)
            if row is None or row.stage != "GENERATING" or not self._live(db, plan):
                return False
            check(
                (draft.attempt.id, draft.attempt.number, draft.attempt.job_id,
                 draft.candidate.target_finding_id, draft.candidate.scope.run_id)
                == (row.id, row.number, row.job_id, row.finding_id, plan.run_id),
                "VALIDATION_FAILED", "attempt_id",
            )
            db.execute(_payloads.insert().values(id=row.id, run_id=plan.run_id, draft=payload))
            db.execute(_history.update().where(_history.c.id == row.id).values(
                stage="VALIDATING", consumed=True, candidate_id=draft.candidate.id,
                artifact_id=draft.artifact.id,
            ))
            return True

    @staticmethod
    def _finish(db, identifier, status, feedback, *, consumed):
        db.execute(_history.update().where(_history.c.id == identifier).values(
            stage=status, feedback=feedback.model_dump(mode="json") if feedback else None,
            consumed=consumed, lease=None, lease_until=0, retry_at=0,
        ))

    def complete(self, plan, slot, status, feedback, receipt=None) -> None:
        with state_write(self.engine) as db:
            row = self._owned(db, slot)
            if row is None or not self._live(db, plan):
                return
            if receipt is not None:
                check(row.stage == "VALIDATING", "VALIDATION_FAILED", "attempt_id")
                db.execute(_payloads.update().where(_payloads.c.id == row.id).values(
                    validation=receipt.model_dump_json().encode(),
                ))
            consumed = row.consumed or (row.stage == "GENERATING" and status == "REJECTED")
            self._finish(db, row.id, status, feedback, consumed=consumed)

    def record_transport(self, plan, slot, failure: TransportFailure, *, retryable: bool) -> bool:
        with state_write(self.engine) as db:
            row = self._owned(db, slot)
            if row is None or row.stage != "GENERATING" or not self._live(db, plan):
                return False
            failures = [*row.transport, failure.model_dump(mode="json")]
            retry = retryable and len(failures) < MAX_DELIVERIES
            db.execute(_history.update().where(_history.c.id == row.id).values(
                transport=failures,
                stage="READY" if retry else "TRANSPORT_UNAVAILABLE",
                feedback=None if retry else {"reasons": ["TRANSPORT_UNAVAILABLE"]},
                retry_at=time() + failure.retry_after if retry and failure.retry_after else 0,
                lease=None, lease_until=0,
            ))
            return retry and not failure.retry_after

    def result(self, plan: TaskDAG, job: Job, fingerprint: str) -> RetryResult:
        with self.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            if not self._live(db, plan):
                return RetryResult("CANCELLED", job.finding_id, ())
            rows = self._rows(db, plan, job, fingerprint)
            if not rows:
                return RetryResult("BUSY", job.finding_id, ())
            latest = rows[-1]
            status, retry_at, receipt = latest.stage, None, None
            if status in _OPEN:
                status = "TRANSPORT_PENDING" if latest.retry_at > time() else "BUSY"
                if status == "TRANSPORT_PENDING":
                    retry_at = latest.retry_at
            elif status == "REJECTED" and latest.number == MAX_ATTEMPTS:
                status = "EXHAUSTED"
            elif status == "APPLICABLE":
                data = db.execute(
                    select(_payloads.c.draft, _payloads.c.validation).where(
                        _payloads.c.id == latest.id,
                    )
                ).one()
                receipt = (DraftReceipt.model_validate_json(data.draft),
                           ValidationReceipt.model_validate_json(data.validation))
            return RetryResult(status, job.finding_id, tuple(map(_attempt_log, rows)),
                               retry_at, receipt)
