"""Exercise the V0 boundary before behavioral validation."""

import json
from hashlib import sha256

import pytest

from backend.core.schemas.models import FileIdentity, SourceLocation
from backend.refactoring.patch_scope import redact_source
from backend.refactoring.providers import Failure, GenerationFailed, groq
from backend.refactoring.python_unit import python_unit_diff, python_unit_source

RAW = b"class Score:\r\n    def score(self, x):\r\n        return x + 0\r\n\r\ny = 4\r\n"
FILE = FileIdentity(
    id="file:one", path="score.py", sha256=sha256(RAW).hexdigest(), subject_sha256="a" * 64,
    is_symlink=False, frozen=False, protected_test=False,
)
LOCATION = SourceLocation.model_construct(
    file_id=FILE.id, file_sha256=FILE.sha256, path=FILE.path, resolution="RESOLVED",
    start_line=2, start_column=5, end_line=3, end_column=21,
)
GOOD = "def score(self, x):\n        return x"


def test_exact_function_change_preserves_crlf_and_surroundings():
    source = redact_source(FILE, RAW, frozenset())
    diff, changes = python_unit_diff(source, LOCATION, GOOD, ())
    assert b"+        return x\r\n" in diff
    assert changes[0].after_sha256 == sha256(RAW.replace(b" + 0", b"")).hexdigest()


@pytest.mark.parametrize("bad", [
    GOOD.replace("score", "other"), GOOD.replace("x):", "x=1):"),
    GOOD + "\n    def extra(self): pass", GOOD + "\ny = 5",
    GOOD + "\n        def nested(): pass", GOOD + "\n# outside",
])
def test_rejects_signature_declarations_and_escape(bad):
    with pytest.raises(GenerationFailed) as exc:
        python_unit_diff(redact_source(FILE, RAW, frozenset()), LOCATION, bad, ())
    assert exc.value.failure == Failure.INVALID_PATCH

def test_masked_unit_is_never_sent():
    with pytest.raises(GenerationFailed) as exc:
        python_unit_source(redact_source(FILE, RAW, frozenset({3})), LOCATION, ())
    assert exc.value.failure == Failure.CONTEXT_REQUIRED


@pytest.mark.asyncio
async def test_structured_unit_transport(monkeypatch):
    source = python_unit_source(redact_source(FILE, RAW, frozenset()), LOCATION, ())
    assert source == GOOD + " + 0"

    def respond(body, _key):
        request = json.loads(body)
        assert request["messages"][1]["content"] == source
        schema = request["response_format"]["json_schema"]["schema"]
        assert set(schema["required"]) == {"replacement", "explanation"}
        assert not schema["additionalProperties"]
        return json.dumps({
            "id": "synthetic", "model": groq.Groq.model,
            "usage": {"prompt_tokens": 100, "completion_tokens": 30},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "replacement": GOOD, "explanation": "Remove redundant addition.",
            })}}],
        }).encode()

    monkeypatch.setenv("GROQ_API_KEY", "synthetic")
    monkeypatch.setattr(groq, "_post", respond)
    result = await groq.Groq(free_plan_confirmed=True).generate_unit(
        source, max_prompt_tokens=6000, max_completion_tokens=800,
    )
    assert json.loads(result.content)["replacement"] == GOOD
