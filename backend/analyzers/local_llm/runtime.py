"""Bounded transport for a single, operator-managed llama.cpp inference slot."""

from __future__ import annotations

import http.client
import json
import math
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

MODEL = "Qwen3-Coder-30B-A3B-Instruct"
REVISION = "ef85c7f175f00be8af4e1de0c14e59ce7e5d0db3"
RUNTIME = "171527522610996f5f0acf12334e185156ca8f44"
OUTPUT_TOKENS = 3072
MARGIN = 512
MAX_BODY = 1 << 20


class ReviewError(ValueError):
    """A bounded failure code whose value is safe to report."""


def strict_json(data: str | bytes):
    def object_pairs(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ReviewError("INVALID_JSON")
        return obj

    def reject_constant(_):
        raise ReviewError("INVALID_JSON")

    try:
        return json.loads(data, object_pairs_hook=object_pairs, parse_constant=reject_constant)
    except (ValueError, RecursionError) as exc:
        raise ReviewError("INVALID_JSON") from exc


@dataclass(frozen=True)
class Profile:
    context: int
    build: str

    @property
    def hard_limit(self) -> int:
        return min(12000 if self.context == 16384 else 9999,
                   self.context - OUTPUT_TOKENS - MARGIN)


class Runtime:
    def __init__(self, base_url: str = "http://127.0.0.1:8080/v1", *, timeout: float = 120):
        url = urlsplit(base_url)
        if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1"}
                or url.path != "/v1" or url.query or url.fragment
                or url.username is not None or url.password is not None):
            raise ValueError("The model endpoint must be an explicit loopback address.")
        if not math.isfinite(timeout) or not 0 < timeout <= 300:
            raise ValueError("The model timeout must be between zero and 300 seconds.")
        self._host = url.hostname
        self._port = url.port or 80
        self._timeout = timeout

    def _request(self, path: str, payload: dict | None = None) -> dict:
        body = None if payload is None else json.dumps(payload, ensure_ascii=True).encode()
        if body is not None and len(body) > MAX_BODY:
            raise ReviewError("REQUEST_SIZE")
        # A direct connection uses neither shell commands, environment proxies nor redirects.
        connection = http.client.HTTPConnection(self._host, self._port, timeout=self._timeout)
        try:
            connection.request("GET" if body is None else "POST", path, body,
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                code = "SERVICE_UNAVAILABLE" if response.status >= 500 else "SERVICE_HTTP"
                raise ReviewError(code)
            response_body = response.read(MAX_BODY + 1)
        except TimeoutError:
            raise ReviewError("TIMEOUT") from None
        except (OSError, http.client.HTTPException):
            raise ReviewError("SERVICE_UNAVAILABLE") from None
        finally:
            connection.close()
        if len(response_body) > MAX_BODY:
            raise ReviewError("RESPONSE_SIZE")
        response_json = strict_json(response_body)
        if not isinstance(response_json, dict):
            raise ReviewError("INVALID_RESPONSE")
        return response_json

    def profile(self) -> Profile:
        try:
            health = self._request("/health")
        except ReviewError as exc:
            if str(exc) != "SERVICE_UNAVAILABLE":
                raise
            health = self._request("/health")  # Only retry readiness, before sending any data.
        props = self._request("/props")
        models = self._request("/v1/models")
        try:
            context = props["default_generation_settings"]["n_ctx"]
            build = props["build_info"]
            slot_count = props["total_slots"]
            model_ids = [item["id"] for item in models["data"]]
            healthy = health["status"] == "ok" and props["is_sleeping"] is False
            template = props["chat_template"]
        except (KeyError, TypeError):
            raise ReviewError("PROFILE_UNVERIFIED") from None
        if (not healthy or model_ids != [MODEL] or type(slot_count) is not int or slot_count != 1
                or type(context) is not int or not OUTPUT_TOKENS + MARGIN < context <= 16384
                or not isinstance(template, str) or not template
                or not isinstance(build, str) or not re.search(r"\b171527522[0-9a-f]*\b", build)):
            raise ReviewError("PROFILE_UNVERIFIED")
        return Profile(context, build)

    def measure(self, request: dict) -> int:
        rendered = self._request("/apply-template", request).get("prompt")
        if not isinstance(rendered, str) or not rendered:
            raise ReviewError("TOKENIZER_UNAVAILABLE")
        response = self._request("/tokenize", {
            "content": rendered, "add_special": True, "parse_special": True,
        })
        tokens = response.get("tokens")
        if (not isinstance(tokens, list) or not tokens
                or any(type(token) is not int for token in tokens)):
            raise ReviewError("TOKENIZER_UNAVAILABLE")
        return len(tokens)

    def generate(self, request: dict, measured: int) -> tuple[str, int]:
        response = self._request("/v1/chat/completions", request)
        try:
            choices = response["choices"]
            choice, = choices
            reason = choice["finish_reason"]
            content = choice["message"]["content"]
            prompt_tokens = response["usage"]["prompt_tokens"]
            output_tokens = response["usage"]["completion_tokens"]
        except (KeyError, TypeError, ValueError):
            raise ReviewError("INVALID_RESPONSE") from None
        if reason != "stop":
            raise ReviewError("TRUNCATED_RESPONSE")
        if (response.get("model") != MODEL or not isinstance(content, str) or not content
                or not isinstance(choices, list) or type(prompt_tokens) is not int
                or prompt_tokens != measured or type(output_tokens) is not int
                or not 0 < output_tokens <= OUTPUT_TOKENS):
            raise ReviewError("USAGE_OR_MODEL_MISMATCH")
        return content, output_tokens
