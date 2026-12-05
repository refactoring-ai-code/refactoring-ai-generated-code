"""FR-036 integration using SQLite, Gate 1, the real scheduler and F11 validation."""

import asyncio
import json
from contextlib import contextmanager
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

import pytest
from sqlalchemy import select
from test_f11_candidates import _ACTOR, _AFTER, _BEFORE, _BROKEN, _SRC
from test_f11_candidates import prepare as prepare

from backend.core.schemas.validation import PatchPolicy, validate_bundle
from backend.refactoring.conflicts import Status
from backend.refactoring.conflicts.dag import build_approved_dag
from backend.refactoring.context.gate1 import load_approval
from backend.refactoring.patch_manager import Egress
from backend.refactoring.providers import Failure, Generation, GenerationFailed, ProviderRegistry
from backend.refactoring.retry import ledger
from backend.refactoring.retry.service import RetryRequests
from backend.storage.database import state_engine, state_write
from backend.storage.input_schema import snapshots
from backend.storage.source_snapshots import SourceSnapshots
from backend.validation.candidates.service import CandidateOutcome
from backend.workers.patch_requests import PatchRequest

_TARGET = "finding:quality"
_SECRET = "provider-private-diagnostic"


class ScriptedProvider:
    name = "fixture"
    model = "synthetic-f11"
    max_parallel = 1

    def __init__(self, replies):
        self.replies = iter(replies)
        self.prompts = []

    async def generate(self, prompt, **_limits):
        packet = json.loads(prompt)
        self.prompts.append(packet)
        reply = next(self.replies)
        if isinstance(reply, GenerationFailed):
            raise reply
        (entry,) = packet["files"]
        original = [line + "\n" for line in entry["lines"]]
        replacement = [line.replace(_BEFORE.decode(), reply.decode()) for line in original]
        diff = "".join(unified_diff(
            original, replacement, "a/" + entry["alias"], "b/" + entry["alias"], n=1,
        ))
        return Generation(json.dumps({"diff": diff, "explanation": _SECRET}), 350, 90, _SECRET)


def _input(prepared, provider):
    validator, approved, _, _, pilot, original = prepared
    egress = Egress(provider.name)
    selection = approved.records[-1]
    request = PatchRequest(_ACTOR, approved.scope.analysis_id, selection.id, egress)
    registry = ProviderRegistry(provider)
    options = {
        "measure_context": len, "effects": {_TARGET: "evidence:analysis"},
        "quality_paths": (_SRC,), "pilot": pilot, "reviewed_java": approved.model_copy(
            update={"records": approved.records[:-1]},
        ), "reviewed_masks": {_SRC: frozenset({1})},
    }
    return validator, registry, request, options, original


async def _run(worker, request, options):
    outcome = (await worker.run(request, **options))[_TARGET]
    return outcome.status, outcome.value


def _prompt_targets(provider):
    first = provider.prompts[0]
    for packet in provider.prompts:
        assert packet["targets"] == first["targets"]
        assert packet["rule"] == first["rule"]
        assert packet["files"] == first["files"]
        assert packet["files"][0]["lines"][0] == "[REDACTED]"
        assert _SRC not in json.dumps(packet)
        correction = packet.get("correction")
        assert correction is None or set(correction) == {
            "previous_attempt", "reasons", "build", "behavior", "quality", "security",
        }


@pytest.mark.asyncio
async def test_three_attempts_with_separate_transport_and_no_fourth(prepare, monkeypatch):
    provider = ScriptedProvider([
        _BROKEN, GenerationFailed(Failure.TIMEOUT), _AFTER, _BROKEN,
    ])
    validator, registry, request, options, original = _input(prepare(retry=True), provider)
    store = validator.sandbox.snapshots
    workspace = store.workspace
    paths = []
    drafts = []

    @contextmanager
    def traced(*args, **kwargs):
        with workspace(*args, **kwargs) as copy:
            paths.append(copy.path)
            assert copy.baseline_sha256 == original[0]
            assert _BEFORE in (copy.path / _SRC).read_bytes()
            yield copy

    def reject(**kwargs):
        drafts.append(kwargs["draft"])
        return CandidateOutcome("REJECTED", ("REGRESSION", _SECRET))

    monkeypatch.setattr(store, "workspace", traced)
    monkeypatch.setattr(validator, "validate", reject)
    worker = RetryRequests(validator, registry, request.egress)
    status, result = await _run(worker, request, options)
    assert status == Status.FAILED
    assert result.status == "EXHAUSTED"
    assert result.target_finding_id == _TARGET
    assert result.for_final_approval() is None
    assert [item.attempt.number for item in result.history] == [1, 2, 3]
    assert len({item.attempt.id for item in result.history}) == 3
    assert {draft.candidate.target_finding_id for draft in drafts} == {_TARGET}
    assert len({draft.attempt.job_id for draft in drafts}) == 1
    assert all(item.attempt.started and item.feedback.reasons == ("REGRESSION",)
               for item in result.history)
    assert [len(item.transport) for item in result.history] == [0, 1, 0]
    assert result.history[1].transport[0].code == Failure.TIMEOUT
    corrections = [packet.get("correction", {}).get("previous_attempt")
                   for packet in provider.prompts]
    assert corrections == [None, 1, 1, 2]
    _prompt_targets(provider)
    assert len(paths) == len(set(paths)) == 4
    assert all(not path.exists() for path in paths)
    assert store.download(_ACTOR, options["reviewed_java"].scope.version_id) == original

    second = RetryRequests(validator, registry, request.egress)
    assert (await _run(second, request, options))[1] == result
    assert len(provider.prompts) == 4
    with store.engine.connect() as db:
        assert _SECRET not in repr(db.execute(select(ledger._history)).all())
        assert _SECRET.encode() not in b"".join(db.scalars(select(ledger._payloads.c.draft)))


@pytest.mark.asyncio
async def test_staged_attempt_resumes_on_new_database_connection(prepare, monkeypatch):
    provider = ScriptedProvider([_AFTER])
    validator, registry, request, options, _ = _input(prepare(retry=True), provider)
    seen = []

    def stop_after_staging(**kwargs):
        seen.append(kwargs["draft"].candidate.id)
        raise RuntimeError(_SECRET)

    monkeypatch.setattr(validator, "validate", stop_after_staging)
    first = RetryRequests(validator, registry, request.egress)
    assert await _run(first, request, options) == (Status.FAILED, None)
    old_engine = validator.sandbox.snapshots.engine
    engine = state_engine(Path(old_engine.url.database))
    try:
        monkeypatch.setattr(validator.sandbox, "snapshots", SourceSnapshots(engine))

        def incomplete(**kwargs):
            seen.append(kwargs["draft"].candidate.id)
            return CandidateOutcome("UNVERIFIED", ("SECURITY_UNVERIFIED",))

        monkeypatch.setattr(validator, "validate", incomplete)
        second = RetryRequests(validator, registry, request.egress)
        status, result = await _run(second, request, options)
        assert status == Status.FAILED
        assert result.status == "UNVERIFIED"
        assert result.for_final_approval() is None
        assert seen == [result.history[0].candidate_id] * 2
        assert result.history[0].attempt.number == 1
        assert len(provider.prompts) == 1
    finally:
        engine.dispose()



@pytest.mark.asyncio
async def test_simultaneous_reservations_and_ambiguous_dispatch(prepare, monkeypatch):
    provider = ScriptedProvider([])
    validator, _, request, options, _ = _input(prepare(retry=True), provider)
    store = validator.sandbox.snapshots
    approval = load_approval(
        store, actor_id=_ACTOR, analysis_id=request.analysis_id, selection_id=request.selection_id,
    )
    plan = build_approved_dag(
        approval, options["reviewed_java"], max_tokens=request.egress.max_prompt_tokens,
        measure_tokens=len, effect_evidence_ids=options["effects"],
    )
    (job,) = plan.jobs
    now = 100.0
    monkeypatch.setattr(ledger, "time", lambda: now)
    a = ledger.RetryLedger(store.engine)
    engine = state_engine(Path(store.engine.url.database))
    b = ledger.RetryLedger(engine)
    try:
        digest = "a" * 64
        claimed = await asyncio.gather(*(
            asyncio.to_thread(repo.claim, plan, job, digest) for repo in (a, b)
        ))
        (slot,) = [item for item in claimed if item is not None]
        now += ledger.LEASE_SECONDS + 1
        restarted = b.claim(plan, job, digest)
        assert restarted.attempt == slot.attempt and restarted.token != slot.token
        assert a.renew(plan, slot) is False
        b.dispatch(plan, restarted)
        now += ledger.LEASE_SECONDS + 1
        assert a.claim(plan, job, digest) is None
        result = a.result(plan, job, digest)
        assert result.status == "UNVERIFIED"
        assert result.history[0].feedback.reasons == ("GENERATION_INTERRUPTED",)
        assert result.history[0].attempt.started
        assert result.for_final_approval() is None
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rate_limit_restart_and_transport_ceiling(prepare, monkeypatch):
    provider = ScriptedProvider([
        GenerationFailed(Failure.RATE_LIMIT, retry_after=7, http_status=429),
        GenerationFailed(Failure.TIMEOUT),
        GenerationFailed(Failure.PROVIDER_ERROR, http_status=503),
    ])
    validator, registry, request, options, _ = _input(prepare(retry=True), provider)
    now = 100.0
    monkeypatch.setattr(ledger, "time", lambda: now)
    worker = RetryRequests(validator, registry, request.egress)
    status, waiting = await _run(worker, request, options)
    assert status == Status.FAILED
    assert waiting.status == "TRANSPORT_PENDING" and waiting.retry_at == 107.0
    assert not waiting.history[0].attempt.started
    assert (await _run(worker, request, options))[1] == waiting
    now = 107.0
    worker = RetryRequests(validator, registry, request.egress)
    status, stopped = await _run(worker, request, options)
    assert status == Status.FAILED
    assert stopped.status == "TRANSPORT_UNAVAILABLE"
    (slot,) = stopped.history
    assert slot.attempt.id == waiting.history[0].attempt.id
    assert not slot.attempt.started
    assert [event.code for event in slot.transport] == [
        Failure.RATE_LIMIT, Failure.TIMEOUT, Failure.PROVIDER_ERROR,
    ]
    assert all("correction" not in packet for packet in provider.prompts)
    assert (await _run(worker, request, options))[1] == stopped


@pytest.mark.asyncio
async def test_real_retry_rechecks_frozen_java_from_v0_and_replays_approval(prepare):
    provider = ScriptedProvider([_BROKEN, _AFTER])
    validator, registry, request, options, original = _input(
        prepare(real=True, retry=True), provider,
    )
    worker = RetryRequests(validator, registry, request.egress)
    status, result = await _run(worker, request, options)
    assert result is not None, f"isolated retry returned {status}"
    assert status == Status.COMPLETED
    rejected, accepted = result.history
    assert (rejected.feedback.build, rejected.feedback.behavior) == ("PASSED", "FAILED")
    assert rejected.feedback.evidence_ids
    assert "REGRESSION" in provider.prompts[1]["correction"]["reasons"]
    assert accepted.status == "APPLICABLE"
    returned, diff, receipt = result.for_final_approval()
    assert validate_bundle(receipt.bundle, patch_policy=prepared_policy(receipt.bundle))
    assert returned.diff_sha256 == sha256(diff).hexdigest()
    results = [item for item in receipt.bundle.records if item.kind == "TestResult"
               and item.subject_sha256 == returned.output_snapshot_sha256]
    (passed,) = results
    assert passed.passed == passed.total == 11 and passed.skipped == 0
    _prompt_targets(provider)
    assert len(validator.quality.inputs) == 4
    assert all(_BEFORE in validator.quality.inputs[i] for i in (0, 2))
    assert validator.sandbox.snapshots.download(_ACTOR, returned.scope.version_id) == original
    replay = RetryRequests(validator, registry, request.egress)
    assert (await _run(replay, request, options))[1].for_final_approval() == (
        returned, diff, receipt,
    )
    assert len(provider.prompts) == 2

    with state_write(validator.sandbox.snapshots.engine) as db:
        db.execute(snapshots.update().values(expires_at="2000-01-01T00:00:00.000000Z"))
    assert validator.sandbox.snapshots.purge_expired() == 1
    with validator.sandbox.snapshots.engine.connect() as db:
        assert not db.execute(select(ledger._payloads)).all()
        assert len(db.execute(select(ledger._history)).all()) == 2


def prepared_policy(bundle):
    baseline = tuple(
        file for file in bundle.files if file.subject_sha256 == bundle.scope.baseline_sha256
    )
    return PatchPolicy(bundle.scope, (_SRC,), baseline, tuple(bundle.test_suites))
