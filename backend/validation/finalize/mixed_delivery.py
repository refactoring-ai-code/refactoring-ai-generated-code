"""Owner-bound publication of one reviewed mixed derivative, separate from single-suite runs."""

import json
import os
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import Column, ForeignKey, LargeBinary, MetaData, String, Table, select

from backend.analyzers.security.scanners import TOOLS, scan_tool
from backend.analyzers.security.script_tools import _inputs
from backend.core.schemas.validation import canonical_sha256
from backend.core.workflow import (
    Gate,
    Mutation,
    State,
    Workflow,
    _apply_transition,
    record_gate_approval,
    utc_now,
)
from backend.storage.database import state_write
from backend.storage.source_snapshots import SnapshotCorrupt, SnapshotUnavailable
from backend.storage.state_schema import approvals, runs
from backend.validation.candidates.analysis import _observation_keys
from backend.validation.finalize.mixed import ReactSeal, _digest, bind_inventory, regressions
from backend.validation.finalize.validation import _archive

_meta = MetaData()
deliveries = Table(
    "genesis_mixed_deliveries",
    _meta,
    Column("run_id", ForeignKey(runs.c.id, ondelete="CASCADE"), primary_key=True),
    Column("inventory", String(64), nullable=False),
    Column("subject", String(64), nullable=False),
    Column("first", String(64)),
    Column("second", String(64)),
    Column("report", LargeBinary),
    Column("checksum", String(64)),
    Column("preflight", String(64), nullable=False),
    Column("archive", LargeBinary),
)


def _require(ok):
    if not ok:
        raise SnapshotCorrupt("Mixed approval or evidence mismatch.")


@dataclass(frozen=True)
class BoundaryResult:
    subject: str
    inventory: str
    tests: tuple[str, ...]
    edges: tuple
    receipt: str


def _transition(db, plan, *states):
    for source, target in zip(states, states[1:]):
        _require(db.scalar(select(runs.c.state).where(runs.c.id == plan.scope.run_id)) == source)
        _apply_transition(db, plan.scope.run_id, source, target, plan.owner, utc_now())


def _scan(files, lock):
    # Empty script manifests declare no packages. Scan their actual pinned runners
    # and React lock separately from the original source scan and delivered ZIP.
    dependencies = dict(files)
    for root, lang in (("service", "PYTHON"), ("client", "JAVASCRIPT"), ("web", "TYPESCRIPT")):
        inputs = _inputs({p: v for p, v in files.items() if p.startswith(root + "/")}, lang)
        _require(inputs is not None)
        name, content = inputs
        dependencies[root + "/" + name] = content
    _require(
        json.loads(files["ui/package.json"])["dependencies"]
        == {"react": json.loads(lock)["packages"]["node_modules/react"]["version"]}
    )
    _require("ui/package-lock.json" not in files)
    dependencies["ui/package-lock.json"] = lock
    cache = os.environ.get("GENESIS_OSV_CACHE")
    with TemporaryDirectory() as temp:
        receipts = [
            scan_tool(
                tool,
                Path(temp),
                dependencies if tool == "osv-scanner" else files,
                Path(cache) if cache else None,
            )
            for tool in TOOLS
        ]
    _require(all(r.status == "COMPLETED" and r.version and r.config_sha256 for r in receipts))
    profiles = [(r.tool, r.version, r.config_sha256, r.included) for r in receipts]
    return profiles, Counter(_observation_keys(receipts, dependencies))


def _comparison(plan, measured):
    # TestResult IDs identify execution records, not stable cases. The inventory
    # seals the actual suites, case IDs, inputs, images and boundary contracts.
    return canonical_sha256(
        {
            **measured,
            "inventory": plan.digest,
            "components": {root: len(records) for root, records in measured["components"].items()},
        }
    )


class MixedDelivery:
    """Installed by the trusted operator. Clients supply no runner, paths or source bytes."""

    def __init__(self, worker, profile):
        self.worker = worker
        self.store = worker.snapshots
        self.profile = profile
        with state_write(self.store.engine) as db:
            _meta.create_all(db)

    def _bound(self, actor, scope):
        metadata = self.store.describe(actor, scope.version_id)
        _require(self.worker._authorized(actor, scope, metadata))
        with self.store.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            _, files = self.store.verify_files(db, actor, scope.version_id)
        suites, edges, candidate = self.profile.resolve(files)
        _require(isinstance(suites.get("ui"), ReactSeal))
        _require(set(suites) == {"", "go", "dotnet", "cpp", "ui", "service", "client", "web"})
        _require(
            {(e.caller, e.callee) for e in edges}
            == {("ui", "service"), ("dotnet", "go"), ("go", "cpp")}
        )
        plan = bind_inventory(self.store, actor, scope, "selection:ui-score", suites, edges)
        after = {**files, "ui/Score.tsx": candidate}
        _require(suites["ui"].candidate == _digest(after))
        return plan, files, after

    def prepare(self, actor, scope):
        """Called by the worker on an authenticated upload before issue selection."""
        Workflow(self.store.engine).create_run(scope, Mutation(actor, uuid4().hex))
        plan, before, after = self._bound(actor, scope)
        preflight = _comparison(plan, self._measure(plan, before, after))
        current, _, _ = self._bound(actor, scope)
        _require(current.digest == plan.digest)
        with state_write(self.store.engine) as db:
            self._check_source(db, plan)
            db.execute(
                deliveries.insert().values(
                    run_id=scope.run_id,
                    inventory=plan.digest,
                    subject=_digest(after),
                    preflight=preflight,
                )
            )
            _transition(
                db,
                plan,
                State.UPLOADED,
                State.BASELINE_CREATED,
                State.LANGUAGE_ROUTED,
                State.ANALYZING,
                State.FINDINGS_READY,
                State.AWAITING_ISSUE_SELECTION,
            )
        return self.menu(actor, scope.analysis_id)

    def _lookup(self, actor, analysis):
        from backend.core.schemas.models import Scope
        from backend.storage.state_schema import versions

        with self.store.engine.connect() as db:
            row = (
                db.execute(
                    select(runs, versions.c.project_id, versions.c.manifest_sha256)
                    .join(versions, runs.c.v0_id == versions.c.id)
                    .where(runs.c.analysis_id == analysis, runs.c.actor_id == actor)
                    .join(deliveries, runs.c.id == deliveries.c.run_id)
                )
                .mappings()
                .first()
            )
        if not row:
            raise SnapshotUnavailable("Unknown mixed analysis.")
        return self._bound(
            actor,
            Scope(
                run_id=row["id"],
                analysis_id=analysis,
                project_id=row["project_id"],
                version_id=row["v0_id"],
                source_revision=row["source_revision"],
                baseline_sha256=row["manifest_sha256"],
            ),
        )

    def _check_source(self, db, plan):
        digest, files = self.store.verify_files(db, plan.owner, plan.scope.version_id)
        _require(digest == plan.scope.baseline_sha256 and _digest(files) == plan.sources_sha256)

    def _read(self, db, plan, after):
        self._check_source(db, plan)
        key = plan.scope.run_id
        row = db.execute(select(deliveries).where(deliveries.c.run_id == key)).mappings().one()
        _require((row.inventory, row.subject) == (plan.digest, _digest(after)))
        for gate, fingerprint in (
            (Gate.ISSUE_SELECTION, row.first),
            (Gate.PATCH_APPROVAL, row.second),
        ):
            if fingerprint:
                _require(
                    db.scalar(
                        select(approvals.c.fingerprint).where(
                            approvals.c.run_id == key,
                            approvals.c.actor_id == plan.owner,
                            approvals.c.gate == gate,
                        )
                    )
                    == fingerprint
                )
        return row

    def menu(self, actor, analysis):
        plan, _, after = self._lookup(actor, analysis)
        with self.store.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            row = self._read(db, plan, after)
            result = {
                "analysis": analysis,
                "inventory": plan.digest,
                "issue": "invalid-score-response",
                "selection": plan.selection,
                "first": row.first,
                "second": row.second,
            }
            if row.first:
                result.update(subject=row.subject, replacement=after["ui/Score.tsx"].decode())
            return result

    def approve(self, actor, analysis, gate, key, inventory, subject):
        plan, before, after = self._lookup(actor, analysis)
        _require(inventory == plan.digest)
        first = gate == Gate.ISSUE_SELECTION
        _require(subject == (None if first else _digest(after)))
        fingerprint = canonical_sha256([inventory, gate.value, subject, key])
        scope = plan.scope
        with state_write(self.store.engine) as db:
            row = self._read(db, plan, after)
            prior = row.first if first else row.second
            if prior:
                _require(prior == fingerprint)
                if not first:
                    _require(row.archive is not None)
            else:
                _require(first or row.first is not None)
                record_gate_approval(
                    db,
                    scope.run_id,
                    gate,
                    "approval:" + uuid4().hex,
                    fingerprint,
                    Mutation(actor, key),
                )
                db.execute(
                    deliveries.update()
                    .where(deliveries.c.run_id == scope.run_id)
                    .values(**{("first" if first else "second"): fingerprint})
                )
                if first:
                    _transition(
                        db,
                        plan,
                        State.REFACTORING,
                        State.VALIDATING_CANDIDATES,
                        State.AWAITING_PATCH_APPROVAL,
                    )
        if first or prior:
            return self.menu(actor, analysis)
        try:
            self._publish(plan, before, after)
        except Exception:
            with state_write(self.store.engine) as db:
                _transition(db, plan, State.COMBINED_VALIDATION, State.UNVERIFIED)
            raise
        return self.menu(actor, analysis)

    def _measure(self, plan, before, after):
        scope = plan.scope
        subject, results = regressions(
            self.worker,
            plan,
            after,
            actor=plan.owner,
            scope=scope,
            selection=plan.selection,
            boundary_runner=self.profile.measure,
        )
        _require(len(results) == 8)
        left, old = _scan(before, self.profile.lock)
        right, new = _scan(after, self.profile.lock)
        _require(left == right and not (new - old))
        return {
            "security": "FINDINGS" if new else "CLEAN",
            "existing_findings": [list(key) for key in sorted(new.elements(), key=str)],
            "scanner_profiles": right,
            "boundary_image": self.profile.image,
            "sandbox_image": self.worker.runtime.image_id,
            "boundaries": results["ui"].receipt,
            "components": {
                root: list(result.tests if root == "ui" else result.test_ids)
                for root, result in results.items()
            },
        }

    def _publish(self, plan, before, after):
        scope = plan.scope
        subject = _digest(after)
        measured = self._measure(plan, before, after)
        current, _, checked = self._bound(plan.owner, scope)
        _require(current.digest == plan.digest and _digest(checked) == subject)
        archive = _archive(after)
        report = {
            "run_id": scope.run_id,
            "analysis_id": scope.analysis_id,
            "version_id": scope.version_id,
            "state": "REPORT_READY",
            "subject": subject,
            "inventory": plan.digest,
            "zip_artifact_id": "artifact:" + sha256(archive).hexdigest(),
            **measured,
            "measurements": [],
            "attempts": [],
            "new_quality_findings": [],
            "new_security_finding_ids": [],
            "timeline": [],
        }
        with state_write(self.store.engine) as db:
            row = self._read(db, plan, after)
            _require(row.first and row.second and row.archive is None)
            _require(row.preflight == _comparison(plan, measured))
            report.update(first=row.first, second=row.second, preflight=row.preflight)
            db.execute(
                deliveries.update()
                .where(deliveries.c.run_id == scope.run_id)
                .values(
                    archive=archive,
                    checksum=canonical_sha256(report),
                    report=json.dumps(report, sort_keys=True).encode(),
                )
            )
            _transition(db, plan, State.COMBINED_VALIDATION, State.FINALIZED, State.REPORT_READY)

    def history(self, actor):
        with self.store.engine.connect() as db:
            ids = db.scalars(
                select(runs.c.analysis_id)
                .join(deliveries)
                .where(runs.c.actor_id == actor, deliveries.c.archive.is_not(None))
                .order_by(runs.c.created_at.desc())
                .limit(50)
            ).all()
        return [self.read(actor, item)[0] for item in ids]

    def read(self, actor, analysis):
        plan, _, after = self._lookup(actor, analysis)
        with self.store.engine.begin() as db:
            db.exec_driver_sql("BEGIN")
            row = self._read(db, plan, after)
            if not row.archive or not row.report:
                raise SnapshotUnavailable("No mixed archive.")
            try:
                data = json.loads(row.report)
            except ValueError:
                raise SnapshotCorrupt("Invalid report.") from None
            _require(row.checksum == canonical_sha256(data))
            _require(
                data["inventory"] == plan.digest
                and data["subject"] == row.subject
                and data["first"] == row.first
                and data["second"] == row.second
                and data["run_id"] == plan.scope.run_id
                and data["analysis_id"] == analysis
                and data["zip_artifact_id"] == "artifact:" + sha256(row.archive).hexdigest()
                and row.archive == _archive(after)
            )
            return data, row.archive
