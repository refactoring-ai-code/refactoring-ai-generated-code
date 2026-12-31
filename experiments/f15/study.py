"""Private local study runner. Only aggregate data and hashes may leave the operator."""

import ast
import concurrent.futures
import datetime
import hashlib
import http.client
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

PRIVATE = Path(".git/f15-private")
MODEL = "Qwen3-Coder-30B-A3B-Instruct"
IMAGE = "sha256:0325bc482e0455dc2870bc80a8a92258086fbfda7971854b6b497868155b4b8a"
RULES = "D103,SIM,PERF,F,E712,C4,RET"
TASKS = [
    ("positive", "strictly positive values", lambda a: [x for x in a if x > 0]),
    ("squares", "squares of all values", lambda a: [x * x for x in a]),
    ("even", "only even values", lambda a: [x for x in a if x % 2 == 0]),
    (
        "distinct",
        "distinct values preserving first occurrence order",
        lambda a: list(dict.fromkeys(a)),
    ),
    ("reverse", "all values in reverse order", lambda a: a[::-1]),
    (
        "running",
        "cumulative totals",
        lambda a: [sum(a[: i + 1]) for i in range(len(a))],
    ),
    (
        "gaps",
        "successive differences, later minus earlier",
        lambda a: [y - x for x, y in zip(a, a[1:])],
    ),
    (
        "bounded",
        "values each clamped to the interval [0,10]",
        lambda a: [min(10, max(0, x)) for x in a],
    ),
    (
        "positions",
        "zero-based indices of all zeros",
        lambda a: [i for i, x in enumerate(a) if x == 0],
    ),
    (
        "negative",
        "absolute values of strictly negative elements only",
        lambda a: [-x for x in a if x < 0],
    ),
    (
        "double",
        "each value twice consecutively",
        lambda a: [x for x in a for _ in range(2)],
    ),
    (
        "chunks",
        "consecutive pairs as sublists keeping any final singleton",
        lambda a: [a[i : i + 2] for i in range(0, len(a), 2)],
    ),
    ("rotate", "all values rotated left by one position", lambda a: a[1:] + a[:1]),
    (
        "suffix",
        "the total from each position through the end",
        lambda a: [sum(a[i:]) for i in range(len(a))],
    ),
    ("odd", "the values at odd zero-based indices", lambda a: a[1::2]),
    ("triples", "multiples of three only", lambda a: [x for x in a if x % 3 == 0]),
    ("sorted_copy", "all values sorted descending", lambda a: sorted(a, reverse=True)),
    (
        "signs",
        "signs (-1 for negative, 0 for zero, 1 for positive)",
        lambda a: [(x > 0) - (x < 0) for x in a],
    ),
]
CASES = [
    [],
    [0],
    [3],
    [-3],
    [1, 1],
    [0, 1, -3, 12, 0, 3],
    [2, -4, 6, 2],
    [-2, 0, 10, 11],
    list(range(-9, 9)),
]
ORDER = ["SEQ1", "PAR1", "PAR2", "SEQ2", "SEQ3", "PAR3"]


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8", newline="\n") as out:
        out.write(json.dumps(data, indent=2, sort_keys=True) + "\n")


def generate(prompt):
    body = dict(
        model=MODEL,
        temperature=0,
        seed=36,
        max_tokens=300,
        cache_prompt=False,
        messages=[dict(role="user", content=prompt + " Output just Python code.")],
    )
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=90)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(body),
            {"Content-Type": "application/json"},
        )
        res = conn.getresponse()
        assert res.status == 200
        data = json.loads(res.read())
        assert data["model"] == MODEL
        content = data["choices"][0]["message"]["content"].strip()
        code = content.removeprefix("```python").removesuffix("```").strip() + "\n"
        return dict(
            code=code,
            usage=data["usage"],
            id=data["id"],
            prompt=prompt,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )
    finally:
        conn.close()


def screen():
    for name, goal, oracle in TASKS:
        path = PRIVATE / (name + ".json")
        if path.exists():
            continue
        data = generate(
            f"Write a standalone Python function {name}(values) for a list of integers. Return a new list containing {goal}. Do not mutate the input. Use builtins only."
        )
        data["tests"] = [[a, oracle(a)] for a in CASES]
        save(path, data)
        print(name, sha(data["code"]), flush=True)


if __name__ == "__main__" and sys.argv[1] == "screen":
    screen()


CHECK = """
import json,sys,subprocess,ast,trace
item=json.load(sys.stdin)
s=item['code']
a=ast.parse(s)
fn,=a.body
assert type(fn)==ast.FunctionDef and fn.name==item['name'] and not fn.decorator_list
assert ast.unparse(fn.args)=='values' and fn.returns is None
assert not any(isinstance(n,(ast.Import,ast.ImportFrom,ast.Global,ast.Nonlocal)) or isinstance(n,ast.Attribute) and n.attr.startswith('_') for n in ast.walk(a))
open('/tmp/unit.py','w').write(s)
lint=subprocess.run(['ruff','check','--isolated','--no-cache','--select',item['rules'],'--output-format','json','/tmp/unit.py'],capture_output=True)
assert lint.returncode in (0,1)
hits=json.loads(lint.stdout)
scope={}
exec(compile(s,'/tmp/unit.py','exec'),scope)
runner=trace.Trace(count=True,trace=False)
passed=True
for arg,expected in item['tests']:
    v=arg.copy()
    result=runner.runfunc(scope[fn.name],v)
    passed &= v==arg and type(result)==list and result is not v and result==expected and all(type(x)==type(y) for x,y in zip(result,expected))
lines={n.lineno for n in ast.walk(fn) if isinstance(n,ast.stmt) and n is not fn and not isinstance(n,ast.Expr) or isinstance(n,ast.Expr) and not isinstance(n.value,ast.Constant)}
seen={n for p,n in runner.results().counts if p=='/tmp/unit.py'}
print(json.dumps(dict(passed=passed,hits=hits,covered=len(lines & seen),lines=len(lines),branches=sum(isinstance(n,(ast.If,ast.IfExp,ast.For,ast.While,ast.comprehension)) for n in ast.walk(fn)))))
"""


def check(name, code, tests):
    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--user",
        "10001:10001",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "384m",
        "--pids-limit",
        "48",
        "--cpus",
        "1",
        "--tmpfs",
        "/tmp:size=16m,noexec",
        "-i",
        IMAGE,
        "python",
        "-IB",
        "-c",
        CHECK,
    ]
    r = subprocess.run(
        command,
        input=json.dumps(dict(name=name, code=code, tests=tests, rules=RULES)),
        capture_output=True,
        text=True,
        timeout=30,
    )
    if r.returncode:
        raise ValueError(r.stderr[-250:])
    return json.loads(r.stdout)


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def edit_prompt(code, hits):
    return (
        "Refactor this function only. Preserve exact signature, input immutability and behavior. "
        "Address these Ruff findings without suppression. Keep all functionality. "
        + json.dumps([h["message"] for h in hits])
        + "\n"
        + code
    )


def prepare():
    tasks = []
    for name, goal, _ in TASKS:
        path = PRIVATE / (name + ".json")
        obj = load(path)
        out = PRIVATE / (name + ".scan")
        if not out.exists():
            save(out, check(name, obj["code"], obj["tests"]))
        scan = load(out)
        codes = [h["code"] for h in scan["hits"]]
        status = "INCLUDED" if scan["passed"] and codes else "EXCLUDED"
        tasks.append(
            dict(
                name=name,
                status=status,
                source=sha(obj["code"]),
                tests=sha(json.dumps(obj["tests"])),
                baseline=digest(path),
                scan=digest(out),
                generation=sha(obj["id"]),
                utc=obj["utc"],
                prompt=sha(obj["prompt"]),
                rules=codes,
                passed=scan["passed"],
                covered=scan["covered"],
                lines=scan["lines"],
                branches=scan["branches"],
                context=sha(edit_prompt(obj["code"], scan["hits"])),
            )
        )
        print(name, status, codes, flush=True)
    save(
        Path("metrics/f15-protocol.json"),
        dict(
            version=1,
            tasks=tasks,
            model=MODEL,
            order=ORDER,
            image=IMAGE,
            environment="Windows i9-14900K / RX 9070 XT Vulkan, llama.cpp b12774-171527522, Docker Linux amd64, Ruff 0.17.4",
            tools=RULES,
            seed=36,
            temperature=0,
            max_tokens=300,
            timeout=90,
            validation_timeout=30,
            retries=0,
            workers=[1, 2],
            cache_prompt=False,
            runner=digest(Path(__file__)),
            scope="All passing Python functions with at least one selected Ruff finding, one function per task. Nine deterministic examples each. No Java inference. No cloud.",
            target=">=50% fewer findings, passing examples, no new rules or decreased statement coverage. Failed attempts remain V0 and in denominators.",
        ),
    )
    print(digest(Path("metrics/f15-protocol.json")))


def runone(task, run):
    name = task["name"]
    path = PRIVATE / (name + ".json")
    scan = PRIVATE / (name + ".scan")
    assert digest(path) == task["baseline"] and digest(scan) == task["scan"]
    obj = load(path)
    prompt = edit_prompt(obj["code"], load(scan)["hits"])
    assert sha(prompt) == task["context"]
    t = time.monotonic()
    record = dict(
        task=name,
        run=run,
        context=task["context"],
        before=len(task["rules"]),
        after=None,
        outcome="ERROR",
        input=None,
        output=None,
        cost=None,
        kept=True,
        success=False,
    )
    try:
        result = generate(prompt)
        save(PRIVATE / run / (name + ".json"), result)
        record.update(
            input=result["usage"]["prompt_tokens"],
            output=result["usage"]["completion_tokens"],
        )
        assert "#" not in result["code"]
        measured = check(name, result["code"], obj["tests"])
        save(PRIVATE / run / (name + ".scan"), measured)
        after = [h["code"] for h in measured["hits"]]
        good = (
            measured["passed"]
            and len(after) < record["before"]
            and set(after) <= set(task["rules"])
            and measured["lines"] > 0
            and measured["covered"] * task["lines"]
            >= task["covered"] * measured["lines"]
        )
        record.update(
            after=len(after),
            rules=after,
            passed=measured["passed"],
            covered=measured["covered"],
            lines=measured["lines"],
            branches=measured["branches"],
            candidate=sha(result["code"]),
            kept=not good,
            success=good and 2 * len(after) <= record["before"],
            outcome="ACCEPTED" if good else "REJECTED",
        )
    except Exception as e:
        record["error"] = type(e).__name__
    record.update(seconds=round(time.monotonic() - t, 4))
    save(PRIVATE / run / (name + ".result"), record)
    return record


def execute():
    path = Path("metrics/f15-protocol.json")
    manifest = load(path)
    assert digest(path) == sys.argv[2] and digest(Path(__file__)) == manifest["runner"]
    tasks = [t for t in manifest["tasks"] if t["status"] == "INCLUDED"]
    assert len(tasks) >= 12
    for run in ORDER:
        start = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(
            1 if run.startswith("SEQ") else 2
        ) as pool:
            rows = list(pool.map(lambda item: runone(item, run), tasks))
        elapsed = round(time.monotonic() - start, 4)
        save(
            Path("results/f15") / (run + ".json"),
            dict(run=run, manifest=digest(path), seconds=elapsed, rows=rows),
        )
        print(run, elapsed, sum(row["success"] for row in rows), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    if sys.argv[1] == "run":
        execute()
