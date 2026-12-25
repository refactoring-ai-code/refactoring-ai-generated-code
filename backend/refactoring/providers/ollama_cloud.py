"""Operator-selected Ollama Cloud through a signed-in loopback daemon only."""

import asyncio
import json
from hashlib import sha256
from http.client import HTTPConnection, HTTPException

from . import Failure, Generation, GenerationFailed
from .groq import _UNIT_SYSTEM

MODELS = ("glm-5.3-flash:cloud", "deepseek-v4.1-flash:cloud")
_SYSTEM = _UNIT_SYSTEM + (
    ' Return a single JSON object with exactly two nonempty strings, "replacement" '
    'and "explanation". Do not use code fences. Copy unchanged lines exactly. '
    'Only change the affected expression or blank a debugger statement. '
    'For an unused local variable, use it in the return expression without '
    'changing the variable declaration or the result. Preserve return types.'
)


_MULTI_SYSTEM = _UNIT_SYSTEM + (
    ' The ordered units are one atomic job. Return only one JSON object with a '
    '"replacements" array of full callable strings in input order and a short '
    '"explanation" string. Do not include file names or omit any unit.'
)


def _post(body: bytes) -> bytes:
    connection = HTTPConnection("127.0.0.1", 11434, timeout=90)
    try:
        connection.request("POST", "/api/chat", body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status == 402:
            raise GenerationFailed(Failure.COST_UNVERIFIED, http_status=402)
        if response.status == 429:
            raise GenerationFailed(Failure.RATE_LIMIT, http_status=429)
        if response.status != 200:
            raise GenerationFailed(Failure.PROVIDER_ERROR, http_status=response.status)
        raw = response.read(96_001)
        if len(raw) > 96_000:
            raise GenerationFailed(Failure.INVALID_RESPONSE)
        return raw
    except TimeoutError:
        raise GenerationFailed(Failure.TIMEOUT) from None
    except (HTTPException, OSError):
        raise GenerationFailed(Failure.PROVIDER_ERROR) from None
    finally:
        connection.close()


class OllamaCloud:
    name = "ollama-cloud"
    max_parallel = 1

    def __init__(self, model: str, *, zero_extra_cost: bool):
        if model not in MODELS:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        self.model = model
        self._approved = zero_extra_cost is True
        self._limited = False

    async def generate(self, *args, **kwargs):
        raise GenerationFailed(Failure.EGRESS_DENIED)

    async def generate_unit(
        self, prompt: str, *, max_prompt_tokens: int, max_completion_tokens: int,
    ) -> Generation:
        return await self._request(prompt, max_prompt_tokens, max_completion_tokens, _SYSTEM)

    async def generate_expression(
        self, prompt: str, *, max_prompt_tokens: int, max_completion_tokens: int,
    ) -> Generation:
        return await self._request(
            prompt, max_prompt_tokens, max_completion_tokens,
            'Simplify the Python boolean comparison while preserving its value. Return only '
            'JSON with "replacement" (the expression alone) and "explanation" strings.',
        )

    async def generate_units(
        self, prompt: str, *, max_prompt_tokens: int, max_completion_tokens: int,
    ) -> Generation:
        return await self._request(prompt, max_prompt_tokens, max_completion_tokens, _MULTI_SYSTEM)

    async def _request(self, prompt, max_prompt_tokens, max_completion_tokens, system):
        if not self._approved:
            raise GenerationFailed(Failure.COST_UNVERIFIED)
        if self._limited:
            raise GenerationFailed(Failure.RATE_LIMIT)
        body = json.dumps({
            "model": self.model, "stream": False, "think": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0, "num_predict": max_completion_tokens},
        }, ensure_ascii=False, separators=(",", ":")).encode()
        if (len(body) + 512 > max_prompt_tokens or max_completion_tokens < 1
                or max_prompt_tokens + max_completion_tokens > 8000):
            raise GenerationFailed(Failure.TOKEN_LIMIT)
        task = asyncio.create_task(asyncio.to_thread(_post, body))
        try:
            raw = await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.gather(task, return_exceptions=True)
            raise
        except GenerationFailed as exc:
            if exc.failure == Failure.COST_UNVERIFIED:
                self._approved = False
            if exc.failure == Failure.RATE_LIMIT:
                self._limited = True
            raise
        try:
            result = json.loads(raw)
            used, produced = result["prompt_eval_count"], result["eval_count"]
            message = result["message"]
            if (result["model"] != self.model or result["done"] is not True
                    or result["done_reason"] != "stop" or message["role"] != "assistant"
                    or type(used) is not int or not 0 < used <= max_prompt_tokens
                    or type(produced) is not int or not 0 < produced <= max_completion_tokens
                    or not isinstance(message["content"], str) or message.get("tool_calls")):
                raise ValueError
            return Generation(message["content"], used, produced, sha256(raw).hexdigest())
        except (ValueError, KeyError, TypeError, RecursionError):
            raise GenerationFailed(Failure.INVALID_RESPONSE) from None
