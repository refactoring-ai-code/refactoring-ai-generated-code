import asyncio
import http.client
import json
from collections import Counter

import f15_local_generation as base
import pytest
from test_f08_issue_selection import gate_api as gate_api
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot

from backend.refactoring.providers import Failure, Generation, GenerationFailed

seen = Counter()
TARGETS = [
    (
        "int remainder(",
        "return available",
        "Use local balance as returned value.",
        "Negate balance.",
    ),
    (
        "func Normalize",
        "if nonnegative",
        "Use logical NOT on nonnegative.",
        "Return minus one in the if branch.",
    ),
    (
        "int Clamp(",
        "return value",
        "Keep ternary. For negative inputs use unused minus one.",
        "Use unused directly for negative inputs.",
    ),
    (
        "bool normalize",
        "return enabled",
        "Simplify boolean comparison.",
        "Always return false at this line.",
    ),
    (
        "def normalize",
        "return ",
        "Remove comparison to True.",
        "Change else branch to minus one.",
    ),
    ("def nonzero", "return ", "Remove comparison to True.", "Always return False."),
    (
        "value: number",
        "debugger;",
        "Delete debugger by emitting an empty string.",
        "Return input unchanged instead of clamping.",
    ),
    (
        "function normalize",
        "debugger;",
        "Delete debugger by emitting an empty string.",
        "Return input unchanged instead of clamping.",
    ),
]


class Cloud:
    name = "qwen-cloud"
    model = "qwen4-max"
    max_parallel = 1

    def __init__(self, **kwargs):
        pass

    def request(self, unit):
        marker, target, rule, mutant = next(row for row in TARGETS if row[0] in unit)
        seen[marker] += 1
        negative = seen[marker] == 1 and marker != "def nonzero"
        lines = unit.splitlines()
        edits = [target]
        if negative and marker == "func Normalize":
            edits.append("return 0")
        if negative and target == "debugger;":
            edits.append("return Math")
        positions = [
            next(i for i, s in enumerate(lines) if s.strip().startswith(prefix))
            for prefix in edits
        ]
        if marker == "int Clamp(" and negative:
            rule = (
                "This is a negative C# unit test. Use the declared "
                "unused variable in the return statement."
            )
            mutant = (
                "For negative input return minus one using negated unused. "
                "For all other inputs return value unchanged."
            )
        request = [
            marker,
            unit,
            rule
            + (
                " For a negative regression test also deliberately do this: " + mutant
                if negative
                else " Preserve behavior."
            ),
            negative,
            [i + 1 for i in positions],
        ]
        conn = http.client.HTTPConnection("127.0.0.1", 18085, timeout=100)
        try:
            conn.request("POST", "/v1/chat/completions", json.dumps(request))
            resp = conn.getresponse()
            if resp.status == 429:
                raise GenerationFailed(Failure.RATE_LIMIT, http_status=429)
            if resp.status != 200:
                raise GenerationFailed(Failure.PROVIDER_ERROR)
            data = json.loads(resp.read())
            assert data["model"] == self.model
            choice = data["choices"][0]
            assert choice["finish_reason"] == "stop"
            output = json.loads(choice["message"]["content"])
            for pos, line in zip(positions, output["lines"], strict=True):
                assert "\n" not in line
                indent = lines[pos][: len(lines[pos]) - len(lines[pos].lstrip())]
                lines[pos] = indent + line.strip() if line.strip() else ""
            candidate = "\n".join(lines) + ("\n" if unit.endswith("\n") else "")
            usage = data["usage"]
            return Generation(
                json.dumps(
                    dict(replacement=candidate, explanation=output["explanation"])
                ),
                usage["prompt_tokens"],
                usage["completion_tokens"],
                data["id"],
            )
        finally:
            conn.close()

    async def generate_unit(self, prompt, **kwargs):
        return await asyncio.to_thread(self.request, json.loads(prompt)["unit"])


@pytest.fixture(autouse=True)
def bind_cloud(monkeypatch):
    seen.clear()
    monkeypatch.setattr(base, "LocalQwen", Cloud)


test_cloud = base.test_local_generation


def test_pair(gate_api, mixed_snapshot, tmp_path, monkeypatch):
    seen.clear()
    base.test_two_local_jobs(gate_api, mixed_snapshot, tmp_path, monkeypatch)
