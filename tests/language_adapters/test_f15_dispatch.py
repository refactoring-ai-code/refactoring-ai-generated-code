"""Real Gate 1 records and Java symbols. No live cloud calls."""

import json
from hashlib import sha256

import pytest
from test_f09_gate1 import make_approved_store as make_approved_store
from test_f09_scheduler import approved_inputs, with_effect_reviews
from test_f10_patch import PATH, SOURCE

from backend.core.schemas.models import FileIdentity, SourceLocation
from backend.refactoring.conflicts.dag import build_approved_dag
from backend.refactoring.patch_manager import Egress, PatchManager
from backend.refactoring.patch_scope import Limits, redact_source
from backend.refactoring.providers import Failure, Generation, GenerationFailed
from backend.refactoring.retry.ledger import DraftReceipt, RetryLedger
from backend.refactoring.unit_scope import unit_diff, unit_source


class LocalReply:
    name = "synthetic"
    model = "synthetic"

    async def generate_unit(self, prompt, **limits):
        request = json.loads(prompt)
        assert len(request["rules"]) == 2
        assert len(request["context"]) == 2
        assert "GENESIS-DUMMY" not in prompt and "class Example" not in prompt
        assert request["unit"] == "public static int work(int x) { return x + 0; }"
        return Generation(json.dumps({
            "replacement": request["unit"].replace("x + 0", "x"),
            "explanation": "Remove redundant addition.",
        }), 800, 40, "synthetic")


@pytest.mark.asyncio
async def test_grouped_unit_bound_to_approval_and_v0(make_approved_store):
    store, selection = make_approved_store({PATH: SOURCE}, {"first": PATH, "second": PATH})
    approval, java = approved_inputs(store, selection)
    reviewed, effects = with_effect_reviews(approval, java)
    plan = build_approved_dag(
        approval, reviewed, max_tokens=6000, measure_tokens=len,
        effect_evidence_ids=effects, unit_scoped=True,
    )
    job, = plan.jobs
    assert set(job.members) == set(selection.selected_finding_ids)
    ledger = RetryLedger(store.engine)
    ledger.bind_units(plan)
    ledger.bind_units(plan)
    manager = PatchManager(
        approval, LocalReply(), Egress("synthetic"), cloud_consent=True, limits=Limits(),
        protected_paths=(), reviewed_masks={},
    )
    draft = await manager.generate(job, approval.sources)
    assert draft.members == job.members
    receipt = DraftReceipt.from_draft(draft)
    assert receipt.proposal.finding_ids == sorted(job.members)
    assert receipt.proposal.targets[0].symbol_id == job.target_symbol_id
    restored = DraftReceipt.model_validate_json(receipt.model_dump_json()).as_draft()
    assert restored.proposal == draft.proposal
    with pytest.raises(ValueError):
        DraftReceipt.model_validate({**receipt.model_dump(), "diff": b"other"})
    assert draft.candidate.changed_files[0].after_sha256 == sha256(
        SOURCE.replace(b"x + 0", b"x"),
    ).hexdigest()
    assert b"GENESIS-DUMMY" not in draft.diff


@pytest.mark.parametrize(("ext", "header", "trailer"), [
    ("java", "public int work(int x)", ";"),
    ("cs", "public int Work(int x)", ";"),
    ("go", "func Work(x int) int", ""),
    ("cpp", "int work(int x)", ";"),
    ("js", "function work(x)", ";"),
    ("ts", "function work(x: number): number", ";"),
])
def test_bounded_replacement(ext, header, trailer):
    unit = header + " {\n  return x + 0" + trailer + "\n}"
    raw = ("// before\n" + unit + "\n// after\n").encode()
    file = FileIdentity(
        id="file:example", path="src/Example." + ext, sha256=sha256(raw).hexdigest(),
        subject_sha256="a" * 64, frozen=False, protected_test=False, is_symlink=False,
    )
    location = SourceLocation.model_construct(
        file_id=file.id, file_sha256=file.sha256, path=file.path, resolution="RESOLVED",
        start_line=2, start_column=1, end_line=4, end_column=2,
    )
    source = redact_source(file, raw, frozenset())
    assert unit_source(source, location, ()) == unit
    _, changes = unit_diff(source, location, unit.replace("x + 0", "x"), (), Limits())
    assert changes[0].after_sha256 == sha256(raw.replace(b"x + 0", b"x")).hexdigest()
    for bad in (unit + "\nclass Extra {}", unit.replace("x", "y"), unit + "\n// outside",
                unit.replace("return x + 0", "int extra = 1"),
                unit.replace("return x + 0", "return x; } void other() { return 0")):
        with pytest.raises(GenerationFailed) as error:
            unit_diff(source, location, bad, (), Limits())
        assert error.value.failure == Failure.INVALID_PATCH



@pytest.mark.asyncio
async def test_worker_rejects_signature_and_continues_after_timeout(
    make_approved_store, tmp_path, monkeypatch,
):
    # Keep two independent callable jobs inside the pilot's single source layout.
    from pathlib import Path
    from types import SimpleNamespace

    from backend.refactoring.providers import groq
    from backend.validation.finalize.authority import review
    from backend.validation.test_adapters.java_pilot import POM, UPLOADED_POM, UPLOADED_SOURCE
    from backend.workers.approved_patches import PatchWorker, ReviewedInputs

    source = SOURCE.replace(b"Example", b"Inventory").replace(
        b"  // An unrelated",
        b"  public static long work(long x) { return x + 0; }\n  // An unrelated",
    )
    files = {UPLOADED_SOURCE: source, UPLOADED_POM: (Path(__file__).parents[2] / POM).read_bytes()}
    store, selection = make_approved_store(
        files, dict.fromkeys(("a", "b", "c"), UPLOADED_SOURCE), target_lines={"c": 3},
    )
    approval, java = approved_inputs(store, selection)
    reviewed, effects = with_effect_reviews(approval, java)
    evidence = tmp_path / "review.json"
    evidence.write_text(ReviewedInputs(
        catalog=reviewed, effects=effects, masks={},
    ).model_dump_json(), encoding="utf8")
    monkeypatch.setenv("GENESIS_PATCH_REVIEW", str(evidence))
    monkeypatch.setenv("GENESIS_GROQ_FREE_PLAN", "1")
    monkeypatch.setenv("GROQ_API_KEY", "synthetic")
    calls = []

    def post(body, _key):
        packet = json.loads(json.loads(body)["messages"][1]["content"])
        calls.append(len(packet["rules"]))
        if calls[-1] == 2:
            raise GenerationFailed(Failure.TIMEOUT)
        return json.dumps({
            "id": "synthetic", "model": groq.Groq.model,
            "usage": {"prompt_tokens": 200, "completion_tokens": 50},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "replacement": packet["unit"].replace("work", "renamed"),
                "explanation": "Unacceptable rename.",
            })}}],
        }).encode()

    monkeypatch.setattr(groq, "_post", post)
    service = SimpleNamespace(
        snapshots=store, policy=SimpleNamespace(versions={"dynamic_execution": "test-v1"}),
    )
    for _ in range(2):
        results = await PatchWorker(service).run(
            selection.actor_id, selection.scope.analysis_id, selection.id,
        )
        assert len(results) == 2
        assert results["finding:a"].value.status == "TRANSPORT_UNAVAILABLE"
        assert results["finding:c"].value.status == "EXHAUSTED"
        assert calls == [2, 2, 2, 1, 1, 1]
        with store.engine.begin() as db:
            assert not review(db, approval.bundle, selection).choices


@pytest.mark.asyncio
async def test_atomic_two_method_dispatch(make_approved_store, monkeypatch):
    paths = ("First.java", "Second.java")
    files = {path: ("class " + path[:-5] + " {\n  public static int work(int x) "
                    "{ return x + 0; }\n}\n").encode() for path in paths}
    store, selection = make_approved_store(files, {"a": paths[0], "b": paths[1]}, combined=True)
    approval, java = approved_inputs(store, selection)
    reviewed, effects = with_effect_reviews(approval, java)

    def plan(catalog):
        dag = build_approved_dag(
            approval, catalog, max_tokens=6000, measure_tokens=len,
            effect_evidence_ids=effects, unit_scoped=True,
        )
        job, = dag.jobs
        return job

    assert plan(reviewed).masked_payload is None
    symbols = sorted(r.id for r in reviewed.records if r.kind == "Symbol" and r.name == "work")
    assert len(symbols) == 2
    records = [r.model_copy(update={"symbol_ids": symbols})
               if r.id in effects.values() else r for r in reviewed.records]
    job = plan(reviewed.model_copy(update={"records": records}))
    assert job.multi_catalog is not None and job.masked_payload
    calls = []

    class Reply(LocalReply):
        async def generate_units(self, prompt, **limits):
            request = json.loads(prompt)
            assert len(request["units"]) == len(request["context"]) == 2
            assert "class First" not in prompt and "class Second" not in prompt
            contexts = json.loads(job.masked_payload)
            for reduced, original in zip(request["context"], contexts, strict=True):
                shared = request["shared_context"]
                assert {**shared, **reduced, "references": {
                    **shared["references"], **reduced["references"],
                }} == original
            from backend.refactoring.providers import ollama_cloud

            def offline(body):
                envelope = json.loads(body)
                assert json.loads(envelope["messages"][1]["content"]) == request
                return json.dumps({
                    "model": envelope["model"], "done": True, "done_reason": "stop",
                    "prompt_eval_count": 1200, "eval_count": 60,
                    "message": {"role": "assistant", "content": "{}"},
                }).encode()

            monkeypatch.setattr(ollama_cloud, "_post", offline)
            provider = ollama_cloud.OllamaCloud(ollama_cloud.MODELS[1], zero_extra_cost=True)
            await provider.generate_units(prompt, **limits)
            calls.append(1)
            return Generation(json.dumps({
                "replacements": [unit.replace("x + 0", "x") for unit in request["units"]],
                "explanation": "Remove redundant additions.",
            }), 1200, 60, "synthetic")

    manager = PatchManager(
        approval, Reply(), Egress("synthetic"), cloud_consent=True, limits=Limits(),
        protected_paths=(), reviewed_masks={},
    )
    draft = await manager.generate(job, approval.sources)
    receipt = DraftReceipt.from_draft(draft)
    assert calls == [1] and receipt.proposal.job_id == job.id
    assert {t.symbol_id for t in receipt.proposal.targets} == set(symbols)
    assert {item.path for item in draft.candidate.changed_files} == set(paths)
