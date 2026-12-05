"""Test the F10 admission boundary and the opt-in, single synthetic Groq invocation."""

import asyncio
import json
import os
import subprocess
from dataclasses import replace
from hashlib import sha256
from urllib.parse import urlparse

import pytest
from test_f09_gate1 import ACTOR
from test_f09_gate1 import make_approved_store as make_approved_store
from test_f09_scheduler import approved_inputs, with_effect_reviews

from backend.core.schemas.models import FileIdentity
from backend.core.schemas.validation import ContractViolation
from backend.refactoring.conflicts import Status
from backend.refactoring.patch_manager import Egress
from backend.refactoring.patch_scope import Limits, redact_source, source_allowed, validate_diff
from backend.refactoring.providers import Failure, GenerationFailed, ProviderRegistry
from backend.refactoring.providers import groq as transport
from backend.refactoring.providers.groq import Groq
from backend.storage.input_schema import consents
from backend.workers.patch_requests import PatchRequest, PatchRequests

PATH = "src/Example.java"
SOURCE = (
    b"class Example {\n"
    b"  public static int work(int x) { return x + 0; }\n"
    b"  // An unrelated comment.\n"
    b"  // password = GENESIS-DUMMY-CREDENTIAL\n"
    b"}\n"
)
CHANGE = (
    "--- a/source-0.java\n"
    "+++ b/source-0.java\n"
    "@@ -1,3 +1,3 @@\n"
    " class Example {\n"
    "-  public static int work(int x) { return x + 0; }\n"
    "+  public static int work(int x) { return x; }\n"
    "   // An unrelated comment.\n"
)


def edit(
    *, alias="source-0.java", start_line=2, original=None, replacement=None,
):
    return {
        "file_alias": alias,
        "start_line": start_line,
        "original_lines": ["  public static int work(int x) { return x + 0; }"]
        if original is None else original,
        "replacement_lines": ["  public static int work(int x) { return x; }"]
        if replacement is None else replacement,
    }


def proposal(**extra):
    return {"first_edit": edit(), "more_edits": [], "explanation": "Preserve behavior."} | extra


def reply(content=None):
    return json.dumps({
        "id": "synthetic-response", "model": Groq.model,
        "choices": [{
            "finish_reason": "stop",
            "message": {"content": json.dumps(proposal() if content is None else content)},
        }],
        "usage": {"prompt_tokens": 123, "completion_tokens": 68},
    }).encode()


@pytest.fixture
def prepared(make_approved_store):
    store, selection = make_approved_store({PATH: SOURCE}, {"example": PATH})
    approval, java = approved_inputs(store, selection)
    reviewed, effects = with_effect_reviews(approval, java)
    policy = Egress("groq", max_completion_tokens=1_200)
    request = PatchRequest(ACTOR, selection.scope.analysis_id, selection.id, policy)
    snapshot = store.download(ACTOR, selection.scope.version_id)
    return store, request, reviewed, effects, snapshot


async def submit(prepared, provider, *, limits=Limits()):
    store, request, java, effects, snapshot = prepared
    workers = PatchRequests(store, ProviderRegistry(provider), request.egress)
    result = await workers.run(
        request, reviewed_java=java, effects=effects, measure_context=len, limits=limits,
    )
    assert store.download(ACTOR, java.scope.version_id) == snapshot
    (outcome,) = result.values()
    return outcome


def check_prompt(body):
    sent = json.loads(body)
    prompt = json.loads(sent["messages"][1]["content"])
    (file,) = prompt["files"]
    if (
        "GENESIS-DUMMY-CREDENTIAL" in body.decode() or PATH in body.decode()
        or not file["writable"] or file["alias"] != "source-0.java"
        or "[REDACTED]" not in file["lines"]
    ):
        pytest.fail("Synthetic source or filename redaction failed.", pytrace=False)
    assert sent["model"] == Groq.model
    assert sent["max_completion_tokens"] == 1_200
    assert len(body) + transport._TEMPLATE_RESERVE <= 6_000


@pytest.mark.asyncio
async def test_groq_candidate(prepared, monkeypatch, tmp_path):
    real = os.environ.get("GENESIS_F10_GROQ_SMOKE") == "1"
    network_post = transport._post
    requests = []
    structure = {}

    def post(body, key):
        check_prompt(body)
        requests.append(len(body))
        if real:
            raw = network_post(body, key)
            try:
                response = json.loads(raw)
                content = json.loads(response["choices"][0]["message"]["content"])
                if isinstance(content, dict):
                    first = content.get("first_edit")
                    more = content.get("more_edits")
                    structure.update(
                        first_edit_present=isinstance(first, dict),
                        more_edits_count=len(more) if isinstance(more, list) else None,
                        first_edit_has_original_lines=isinstance(first, dict)
                        and isinstance(first.get("original_lines"), list),
                        first_edit_has_replacement_lines=isinstance(first, dict)
                        and isinstance(first.get("replacement_lines"), list),
                    )
            except (KeyError, IndexError, TypeError, ValueError):
                pass
            return raw
        return reply()

    if not real:
        monkeypatch.setenv("GROQ_API_KEY", "dummy-local-test-value")
    monkeypatch.setattr(transport, "_post", post)
    outcome = await submit(prepared, Groq(free_plan_confirmed=True))
    if outcome.status != Status.COMPLETED:
        failure = outcome.value.failure if outcome.value else "worker failed"
        if real:
            print(json.dumps({
                "calls_attempted": len(requests), "failure": str(failure),
                "http_status": outcome.value.http_status if outcome.value else None,
                "diff_structure": structure,
            }))
        pytest.fail(f"Patch was not generated: {failure}", pytrace=False)
    draft = outcome.value.draft
    assert draft.candidate.changed_files[0].path == PATH
    assert draft.candidate.applicability == "UNVERIFIED"
    assert draft.candidate.behavior_status == "UNVERIFIED"
    assert draft.candidate.output_snapshot_sha256 is None
    assert draft.attempt.number == 1
    assert sha256(draft.diff).hexdigest() == draft.artifact.sha256
    assert b"GENESIS-DUMMY-CREDENTIAL" not in draft.diff
    assert len(requests) == 1
    derivative = tmp_path / "apply-check"
    target = derivative / PATH
    target.parent.mkdir(parents=True)
    target.write_bytes(SOURCE)
    check = subprocess.run(
        ["git", "apply", "--check", "-"], cwd=derivative, input=draft.diff,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    assert check.returncode == 0
    assert target.read_bytes() == SOURCE
    if real:
        print(json.dumps({
            "provider": "groq", "model": Groq.model, "calls": len(requests),
            "request_bytes": requests[0], "prompt_tokens": draft.prompt_tokens,
            "max_prompt_tokens": 6_000, "max_completion_tokens": 1_200,
            "completion_tokens": draft.completion_tokens,
            "response_id_sha256": draft.response_sha256,
            "diff_sha256": draft.artifact.sha256, "diff_bytes": len(draft.diff), "changed_files": 1,
            "gate1": "verified", "cloud_consent": "verified", "source_masked": True,
            "baseline_unchanged": True, "git_apply_check": True,
        }, sort_keys=True))


@pytest.mark.asyncio
@pytest.mark.parametrize(("response", "failure"), [
    (reply(proposal(paths=["forged.java"])), Failure.INVALID_RESPONSE),
    (reply({"diff": "--- a/source-0.java\n+++ b/source-0.java\n"}), Failure.INVALID_RESPONSE),
    (reply({"explanation": "No edits.", "more_edits": []}), Failure.INVALID_RESPONSE),
    (reply(proposal(first_edit=edit(alias="../protected.java"))), Failure.INVALID_RESPONSE),
    (reply(proposal(first_edit=edit(alias="source-77.java"))), Failure.INVALID_PATCH),
    (reply(proposal(first_edit=edit(start_line=3))), Failure.INVALID_PATCH),
    (reply(proposal(first_edit=edit(original=["stale line"]))), Failure.INVALID_PATCH),
    (reply(proposal(first_edit=edit(replacement=["return x;\nforged"]))), Failure.INVALID_RESPONSE),
    (reply(proposal(first_edit=edit(replacement=["[REDACTED]"]))), Failure.INVALID_PATCH),
], ids=[
    "extra-schema-field", "header-only", "missing-first-edit", "traversal", "outside-allowlist",
    "wrong-line-number", "stale-hunk", "line-injection", "mask-tamper",
])
async def test_rejected_admission(prepared, monkeypatch, response, failure):
    monkeypatch.setenv("GROQ_API_KEY", "dummy-local-test-value")
    monkeypatch.setattr(transport, "_post", lambda *_: response)
    result = await submit(prepared, Groq(free_plan_confirmed=True))
    assert result.status == Status.FAILED
    assert result.value.failure == failure
    assert result.value.draft is None


@pytest.mark.asyncio
async def test_changed_line_cap(prepared, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy-local-test-value")
    monkeypatch.setattr(transport, "_post", lambda *_: reply())
    result = await submit(prepared, Groq(free_plan_confirmed=True), limits=Limits(changed_lines=1))
    assert result.value.failure == Failure.INVALID_PATCH


@pytest.mark.parametrize("path", [
    "src/test/java/Example.java", "src/ExampleTest.java", "src/example_test.go",
    "rules/quality.py", "some/Rulesets/config.py", "V0/Main.java", "config/pmd.xml",
])
def test_default_protected_paths(path):
    assert not source_allowed(
        FileIdentity(
            id="file:target", path=path, sha256="a" * 64, subject_sha256="b" * 64,
            is_symlink=False, frozen=False, protected_test=False,
        ),
        (),
    )


@pytest.mark.parametrize("flag", ["frozen", "protected_test", "is_symlink"])
def test_manifest_protection(flag):
    fields = dict(
        id="file:target", path=PATH, sha256="a" * 64, subject_sha256="b" * 64,
        is_symlink=False, frozen=False, protected_test=False,
    )
    fields[flag] = True
    assert not source_allowed(FileIdentity(**fields), ())


@pytest.mark.asyncio
async def test_missing_approval_or_cloud_consent(prepared, monkeypatch):
    monkeypatch.setattr(transport, "_post", lambda *_: pytest.fail("Provider contacted"))
    store, request, java, effects, _ = prepared
    workers = PatchRequests(store, ProviderRegistry(Groq(free_plan_confirmed=True)), request.egress)
    with pytest.raises(ContractViolation):
        await workers.run(
            replace(request, selection_id="selection:other"), effects=effects, measure_context=len,
        )
    with store.engine.begin() as db:
        db.execute(consents.update().where(consents.c.kind == "cloud_transmission").values(
            granted=False,
        ))
    with pytest.raises(GenerationFailed, match="EGRESS_DENIED"):
        await workers.run(request, effects=effects, measure_context=len, reviewed_java=java)


@pytest.mark.asyncio
async def test_missing_effects_blocks_dispatch(prepared, monkeypatch):
    monkeypatch.setattr(transport, "_post", lambda *_: pytest.fail("Provider contacted"))
    store, request, java, _, _ = prepared
    workers = PatchRequests(store, ProviderRegistry(Groq(free_plan_confirmed=True)), request.egress)
    result = await workers.run(request, effects={}, measure_context=len, reviewed_java=java)
    (job,) = result.values()
    assert job.status == Status.CONTEXT_REQUIRED
    assert job.value is None


@pytest.mark.asyncio
async def test_cost_and_tokens_fail_before_network(prepared, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy-local-test-value")
    monkeypatch.setattr(transport, "_post", lambda *_: pytest.fail("Provider contacted"))
    result = await submit(prepared, Groq())
    assert result.value.failure == Failure.COST_UNVERIFIED
    with pytest.raises(GenerationFailed, match="TOKEN_LIMIT"):
        await Groq(free_plan_confirmed=True).generate(
            "synthetic", max_prompt_tokens=10, max_completion_tokens=50,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "failure"), [
    (429, Failure.RATE_LIMIT), (None, Failure.TIMEOUT),
])
async def test_transport_errors_do_not_start_patch_attempts(prepared, monkeypatch, status, failure):
    calls = 0

    class Connection:
        def __init__(self, host, **_):
            assert host == "api.groq.com"

        def request(self, method, path, **_):
            assert (method, urlparse(path).path) == ("POST", "/openai/v1/chat/completions")
            nonlocal calls
            calls += 1
            if status is None:
                raise TimeoutError

        def getresponse(self):
            return self

        @property
        def status(self):
            return status

        def getheader(self, name, _):
            assert name == "Retry-After"
            return "7"

        def close(self):
            pass

    monkeypatch.setenv("GROQ_API_KEY", "dummy-local-test-value")
    monkeypatch.setattr(transport, "HTTPSConnection", Connection)
    result = await submit(prepared, Groq(free_plan_confirmed=True))
    assert result.status == Status.FAILED
    assert result.value.failure == failure
    assert result.value.retry_after == (7 if status == 429 else None)
    assert result.value.draft is None
    assert calls == 1


def test_multi_file_guard_and_crlf():
    raw = SOURCE.replace(b"\n", b"\r\n")
    identity = FileIdentity(
        id="file:target", path=PATH, sha256=sha256(raw).hexdigest(), subject_sha256="b" * 64,
        is_symlink=False, frozen=False, protected_test=False,
    )
    source = redact_source(identity, raw, frozenset())
    alias2 = "source-1.java"
    other_file = identity.model_copy(update={"id": "file:other", "path": "Other.java"})
    other = replace(source, file=other_file)
    diff, (change,) = validate_diff(CHANGE, {"source-0.java": source}, Limits())
    assert b"--- a/src/Example.java\t\n" in diff
    assert change.after_sha256 == sha256(raw.replace(b"x + 0", b"x")).hexdigest()
    with pytest.raises(GenerationFailed, match="INVALID_PATCH"):
        validate_diff(
            CHANGE + CHANGE.replace("source-0.java", alias2),
            {"source-0.java": source, alias2: other}, Limits(files=1),
        )


@pytest.mark.asyncio
async def test_cancellation_keeps_slot_until_transport_ends(monkeypatch):
    from threading import Event

    running, release = Event(), Event()

    def post(*_):
        running.set()
        release.wait(3)
        return reply()

    monkeypatch.setenv("GROQ_API_KEY", "dummy-local-test-value")
    monkeypatch.setattr(transport, "_post", post)
    provider = Groq(free_plan_confirmed=True)
    task = asyncio.create_task(provider.generate(
        "synthetic", max_prompt_tokens=6_000, max_completion_tokens=800,
    ))
    assert await asyncio.to_thread(running.wait, 3)
    task.cancel()
    await asyncio.sleep(0)
    assert not task.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_admits_narrow_hunk_with_known_masked_context():
    identity = FileIdentity(
        id="file:target", path=PATH, sha256=sha256(SOURCE).hexdigest(), subject_sha256="b" * 64,
        is_symlink=False, frozen=False, protected_test=False,
    )
    source = redact_source(identity, SOURCE, frozenset())
    input_diff = (
        "diff --git a/source-0.java b/source-0.java\n"
        "--- a/source-0.java\n"
        "+++ b/source-0.java\n"
        "@@ -2 +2 @@ work\n"
        "-  public static int work(int x) { return x + 0; }\n"
        "+  public static int work(int x) { return x; }"
    )
    rendered, (change,) = validate_diff(input_diff, {"source-0.java": source}, Limits())
    assert b" class Example {" in rendered
    assert change.after_sha256 == sha256(SOURCE.replace(b"x + 0", b"x")).hexdigest()
    masked_context = CHANGE.replace("-1,3 +1,3", "-1,4 +1,4") + " [REDACTED]\n"
    visible_diff, _ = validate_diff(masked_context, {"source-0.java": source}, Limits())
    assert visible_diff == rendered
    assert b"   // An unrelated comment." in rendered
    assert b"[REDACTED]" not in rendered


def test_groq_derives_new_hunk_offsets_without_model_arithmetic():
    from backend.refactoring.providers.groq_hunks import to_proposal

    payload = proposal(
        first_edit=edit(start_line=1, original=[], replacement=["// header"]),
        more_edits=[edit(start_line=3, original=["  // An unrelated comment."], replacement=[])],
    )
    diff = json.loads(to_proposal(json.dumps(payload)))["diff"]
    assert "@@ -0,0 +1,1 @@\n+// header\n" in diff
    assert "@@ -3,1 +3,0 @@\n-  // An unrelated comment.\n" in diff
