"""Ollama egress and response boundaries without any model calls."""

import asyncio
import json

import pytest

from backend.refactoring.providers import Failure, GenerationFailed, ollama_cloud


def send(provider, prompt="{}"):
    return asyncio.run(provider.generate_unit(
        prompt, max_prompt_tokens=6000, max_completion_tokens=800,
    ))


def test_ollama_permission_limits_and_quota(monkeypatch):
    calls = []

    def limited(body):
        calls.append(body)
        raise GenerationFailed(Failure.RATE_LIMIT, http_status=429)

    monkeypatch.setattr(ollama_cloud, "_post", limited)
    model = ollama_cloud.MODELS[0]
    with pytest.raises(GenerationFailed, match="EGRESS_DENIED"):
        ollama_cloud.OllamaCloud("other", zero_extra_cost=True)
    with pytest.raises(GenerationFailed, match="COST_UNVERIFIED"):
        send(ollama_cloud.OllamaCloud(model, zero_extra_cost=False))
    provider = ollama_cloud.OllamaCloud(model, zero_extra_cost=True)
    with pytest.raises(GenerationFailed, match="TOKEN_LIMIT"):
        send(provider, "x" * 6000)
    with pytest.raises(GenerationFailed, match="EGRESS_DENIED"):
        asyncio.run(provider.generate("file"))
    assert not calls
    for _ in range(2):
        with pytest.raises(GenerationFailed, match="RATE_LIMIT"):
            send(provider)
    assert len(calls) == 1


def test_ollama_verifies_identity_and_usage(monkeypatch):
    model = ollama_cloud.MODELS[1]
    provider = ollama_cloud.OllamaCloud(model, zero_extra_cost=True)
    response = {
        "model": model, "done": True, "done_reason": "stop",
        "prompt_eval_count": 133, "eval_count": 21,
        "message": {"role": "assistant", "content": "{}"},
    }

    def reply(body):
        request = json.loads(body)
        assert request["model"] == model and request["stream"] is False
        assert request["messages"][1] == {"role": "user", "content": "{}"}
        assert request["options"]["num_predict"] == 800
        return json.dumps(response).encode()

    monkeypatch.setattr(ollama_cloud, "_post", reply)
    generation = send(provider)
    assert (generation.prompt_tokens, generation.completion_tokens) == (133, 21)
    for key, invalid in [
        ("model", "other"), ("done", False), ("done_reason", "length"),
        ("eval_count", 801), ("prompt_eval_count", True),
    ]:
        with monkeypatch.context() as patch:
            patch.setitem(response, key, invalid)
            with pytest.raises(GenerationFailed, match="INVALID_RESPONSE"):
                send(provider)


def test_payment_required_disables_all_further_dispatch(monkeypatch):
    calls = []

    class Daemon:
        status = 402

        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 11434)

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/api/chat"
            calls.append(path)

        def getresponse(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr(ollama_cloud, "HTTPConnection", Daemon)
    provider = ollama_cloud.OllamaCloud(ollama_cloud.MODELS[0], zero_extra_cost=True)
    for status in (402, None):
        with pytest.raises(GenerationFailed, match="COST_UNVERIFIED") as failure:
            send(provider)
        assert failure.value.http_status == status
    assert calls == ["/api/chat"]
