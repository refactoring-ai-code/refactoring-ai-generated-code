"""Owner-scoped projections of the existing run, retry, and artifact stores."""

import json
import re
from base64 import b64decode
from binascii import Error as DecodeError
from hashlib import sha256

from sqlalchemy import (
    JSON,
    Column,
    LargeBinary,
    MetaData,
    String,
    Table,
    and_,
    inspect,
    select,
)

from backend.core.schemas.models import Artifact, ContractBundle, Evidence, Finding, Metric, Scope
from backend.core.workflow import State, utc_now
from backend.reporting.comparison import comparisons
from backend.storage.input_schema import snapshots
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.storage.state_schema import (
    analysis_results,
    approvals,
    attempts,
    events,
    runs,
    versions,
)

# Read-only projections keep reporting usable in the API image, which omits the workers.
_metadata = MetaData()
_finalizations = Table(
    "genesis_patch_finalizations", _metadata,
    Column("run_id", String), Column("approval_id", String),
    Column("request_sha256", String), Column("receipt", LargeBinary),
    Column("evidence", LargeBinary),
    Column("archive_sha256", String),
)
_retry = Table(
    "genesis_retry_attempts", _metadata,
    Column("id", String), Column("run_id", String),
    Column("stage", String), Column("transport", JSON),
)
_ATTEMPT_STAGES = {
    "READY", "GENERATING", "VALIDATING", "APPLICABLE", "REJECTED", "FAILED",
    "UNVERIFIED", "TRANSPORT_UNAVAILABLE",
}


def _owned(actor):
    return (
        select(
            runs.c.id.label("run_id"), runs.c.analysis_id, runs.c.state, runs.c.created_at,
            runs.c.source_revision, versions.c.project_id, versions.c.id.label("version_id"),
            versions.c.manifest_sha256,
            and_(
                snapshots.c.purged_at.is_(None), snapshots.c.expires_at > utc_now(),
            ).label("report_available"),
        )
        .join(versions, versions.c.id == runs.c.v0_id)
        .join(snapshots, snapshots.c.version_id == versions.c.id)
        .where(
            runs.c.actor_id == actor, versions.c.actor_id == actor,
            versions.c.v0_id == versions.c.id,
        )
    )


def _summary(row):
    fields = (
        "run_id", "analysis_id", "version_id", "project_id", "source_revision",
        "state", "created_at", "report_available",
    )
    return {key: row[key] for key in fields}


def history(engine, actor, limit, offset):
    with engine.connect() as db:
        rows = db.execute(
            _owned(actor).order_by(runs.c.created_at.desc(), runs.c.id.desc())
            .offset(offset).limit(limit + 1)
        ).mappings().all()
    return {
        "runs": [_summary(row) for row in rows[:limit]],
        "next_offset": offset + limit if len(rows) > limit else None,
    }


def _finalization(db, scope, actor):
    if not inspect(db).has_table(_finalizations.name):
        return None
    return db.execute(
        select(_finalizations.c.receipt, _finalizations.c.evidence, _finalizations.c.archive_sha256)
        .join(approvals, and_(
            approvals.c.id == _finalizations.c.approval_id,
            approvals.c.run_id == _finalizations.c.run_id,
            approvals.c.fingerprint == _finalizations.c.request_sha256,
        ))
        .where(
            _finalizations.c.run_id == scope.run_id, approvals.c.actor_id == actor,
            approvals.c.gate == "PATCH_APPROVAL",
        )
    ).mappings().one_or_none()


def _analysis(db, scope):
    row = db.execute(
        select(analysis_results.c.bundle, analysis_results.c.bundle_sha256)
        .where(analysis_results.c.run_id == scope.run_id)
    ).one_or_none()
    if row is None:
        return None
    if sha256(row.bundle).hexdigest() != row.bundle_sha256:
        raise SnapshotCorrupt("Stored analysis differs from its digest.")
    bundle = ContractBundle.model_validate_json(row.bundle)
    if bundle.scope != scope or bundle.mode != "INTERCHANGE":
        raise SnapshotCorrupt("Stored analysis has inconsistent identity.")
    return bundle


def _attempts(db, run_id, actor):
    query = select(attempts.c.id, attempts.c.created_at).where(
        attempts.c.actor_id == actor, attempts.c.run_id == run_id,
    )
    if inspect(db).has_table(_retry.name):
        query = query.add_columns(_retry.c.stage, _retry.c.transport).outerjoin(
            _retry, and_(_retry.c.id == attempts.c.id, _retry.c.run_id == attempts.c.run_id)
        )
    return [
        {
            "attempt_id": row.id, "created_at": row.created_at,
            "stage": row["stage"] if row.get("stage") in _ATTEMPT_STAGES else "UNKNOWN",
            "transport_failure_count": len(row.get("transport") or ()),
        }
        for row in db.execute(query.order_by(attempts.c.created_at, attempts.c.id)).mappings()
    ]


def _recorded_metrics(scope, bundle, proof, final_subject):
    proof_records = proof.get("records", [])
    models = {"Metric": Metric, "Evidence": Evidence, "Finding": Finding}
    combined = [models[row["kind"]].model_validate(row) for row in proof_records
                if row.get("kind") in models]
    baseline = [record for record in (bundle.records if bundle else [])
                if record.subject_sha256 == scope.baseline_sha256 and record.scope == scope]
    combined = [
        item for item in combined if item.scope == scope
        and item.subject_sha256 in (scope.baseline_sha256, final_subject)
    ]
    artifacts = {a.id: a for a in (bundle.artifacts if bundle else [])}
    artifacts.update((a.id, a) for a in map(Artifact.model_validate, proof.get("artifacts", [])))
    evidence = {
        record.id: record for record in (*baseline, *combined)
        if isinstance(record, Evidence) and record.verification == "VERIFIED"
        and record.artifact_id in artifacts
    }
    combined_metrics = [
        item for item in combined if isinstance(item, Metric)
        and item.subject_sha256 == (
            scope.baseline_sha256 if item.phase == "BASELINE" else final_subject
        )
    ]
    names = {item.name for item in combined_metrics}
    metrics = [
        item for item in baseline if isinstance(item, Metric)
        and item.phase == "BASELINE" and item.name not in names
    ] + combined_metrics
    return metrics, evidence, artifacts, combined


def _new_findings(proof, evidence, artifacts, combined, final_subject):
    static = {}
    for record in evidence.values():
        if record.subject_sha256 != final_subject or record.tool.tool_id not in {"pmd", "cpd"}:
            continue
        encoded = proof.get("payloads", {}).get(record.artifact_id)
        artifact = artifacts[record.artifact_id]
        if encoded is None or artifact.redaction != "NO_SENSITIVE_CONTENT":
            continue
        try:
            raw = b64decode(encoded, validate=True)
            if sha256(raw).hexdigest() != artifact.sha256:
                continue
            facts = json.loads(raw)
        except (DecodeError, ValueError):
            continue
        if (
            isinstance(facts, dict)
            and "baseline_report_sha256" in facts and "combined_report_sha256" in facts
            and type(facts.get("new_findings")) is int and facts["new_findings"] >= 0
        ):
            static[record.tool.tool_id] = {
                "tool": record.tool.tool_id, "new_findings": facts["new_findings"],
                "evidence_id": record.id,
            }
    new_ids = set(proof.get("new_security_finding_ids", []))
    security = [
        record.id for record in combined if isinstance(record, Finding)
        and record.id in new_ids and record.subject_sha256 == final_subject
    ]
    return list(static.values()), security


def _unit_summary(proof, receipt, zip_id):
    """Validate finalized counters against their selected jobs and archive verdict."""
    summary = proof.get("unit_outcomes")
    if summary is None:
        return {}
    try:
        units = summary["units"]
        chosen = {item["job_id"] for item in receipt["selected"]}
        ids = {unit["job_id"] for unit in units}
        validated = bool(zip_id) and receipt["verdict"] == "VALIDATED"
        solved = chosen if validated else set()
        if not units or len(ids) != len(units) or not chosen <= ids:
            raise ValueError
        for item in units:
            key = item["job_id"]
            if (set(item) != {"job_id", "selected", "stage", "solved", "kept_at_v0"}
                    or not re.fullmatch(r"job:[a-f0-9]{64}", key)
                    or item["selected"] is not (key in chosen)
                    or item["solved"] is not (key in solved)
                    or item["kept_at_v0"] is not (key not in solved)
                    or key in chosen and item["stage"] != "APPLICABLE"
                    or item["stage"] not in {"APPLICABLE", "REJECTED", "CONTEXT_REQUIRED",
                                             "UNVERIFIED", "TRANSPORT_UNAVAILABLE"}):
                raise ValueError
        counts = {
            "denominator": len(ids), "solved": len(solved),
            "rejected": sum(u["stage"] == "REJECTED" for u in units),
            "kept_at_v0": len(ids - solved), "still_open": len(ids - solved),
        }
        if any(type(summary[k]) is not int or summary[k] != v for k, v in counts.items()):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError):
        raise SnapshotCorrupt("Inconsistent unit evidence.") from None
    return {"unit_outcomes": {**counts, "units": units}}


def report(engine, actor, analysis_id):
    with engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        query = _owned(actor).where(runs.c.analysis_id == analysis_id)
        row = db.execute(query).mappings().one_or_none()
        if row is None or not row.report_available:
            raise SnapshotUnavailable()
        result = _summary(row)
        scope = Scope(
            run_id=row.run_id, analysis_id=row.analysis_id, version_id=row.version_id,
            project_id=row.project_id, source_revision=row.source_revision,
            baseline_sha256=row.manifest_sha256,
        )
        bundle = _analysis(db, scope)
        finalization = _finalization(db, scope, actor)
        attempt_history = _attempts(db, scope.run_id, actor)
        timeline = db.execute(
            select(events.c.target_state, events.c.created_at)
            .where(events.c.run_id == scope.run_id).order_by(events.c.id)
        ).mappings().all()

    receipt = json.loads(finalization.receipt) if finalization and finalization.receipt else {}
    proof = json.loads(finalization.evidence) if finalization and finalization.evidence else {}
    if receipt and Scope.model_validate(receipt["scope"]) != scope:
        raise SnapshotCorrupt("Stored finalization has inconsistent identity.")
    validation = proof.get("validation", {})
    final_subject = validation.get("subject_sha256")
    metrics, evidence, artifacts, combined = _recorded_metrics(scope, bundle, proof, final_subject)
    quality, security = _new_findings(proof, evidence, artifacts, combined, final_subject)
    archive_id = receipt.get("artifact_id")
    zip_id = (
        archive_id if finalization and finalization.archive_sha256
        and row.state in {State.FINALIZED, State.REPORT_READY}
        and archive_id == f"artifact:{finalization.archive_sha256}" else None
    )
    return {
        **result, **_unit_summary(proof, receipt, zip_id),
        "measurements": comparisons(metrics, evidence), "attempts": attempt_history,
        "timeline": [dict(event) for event in timeline], "new_quality_findings": quality,
        "new_security_finding_ids": security, "zip_artifact_id": zip_id,
    }
