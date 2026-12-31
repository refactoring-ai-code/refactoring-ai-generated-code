import base64
import getpass
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from budget import permitted

bridge = """
import base64,json,subprocess,sys,os,threading,http.server
class Proxy(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  n=int(self.headers.get('Content-Length','0'))
  if n>1048576:self.send_error(413);return
  print(json.dumps([self.command,self.path,base64.b64encode(self.rfile.read(n)).decode()]),flush=True)
  status,data=json.loads(input())
  body=base64.b64decode(data)
  self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
 do_POST=do_GET
s=http.server.HTTPServer(('127.0.0.1',18085),Proxy)
threading.Thread(target=s.serve_forever,daemon=True).start()
os.environ['GENESIS_F15_LOCAL_PORT']='18085'
sys.exit(subprocess.call([sys.executable,'-B','-m','pytest','-c','backend/pyproject.toml','--rootdir','.','-s','-q','--tb=short',*sys.argv[1:]],stdin=subprocess.DEVNULL,stdout=sys.stderr))
"""
if __name__ != "__main__" or os.getenv("CI") or os.getenv("GENESIS_FREE_ONLY") != "1":
    raise SystemExit(
        "Requires an interactive operator and confirmed quota-only access."
    )
img = subprocess.check_output(
    [
        "docker",
        "image",
        "inspect",
        "genesis-sandbox:security155",
        "--format",
        "{{.Id}}",
    ],
    text=True,
).strip()
cmd = [
    "docker",
    "run",
    "-e",
    "PYTHONPATH=/work/tests/validation",
    "-v",
    str(Path.cwd() / "experiments/cloud155/matrix.py") + ":/work/c156.py:ro",
    *[
        arg
        for path in (
            "backend/language_adapters/cpp/toolchain",
            "tests/validation",
            "backend/api",
            "backend/validation",
            "backend/workers",
            "backend/refactoring",
        )
        for arg in ("-v", str(Path.cwd() / path) + ":/work/" + path + ":ro")
    ],
    "-v",
    str(Path.cwd() / "infrastructure") + ":/work/infrastructure:ro",
    "--rm",
    "-i",
    "--network",
    "none",
    "-v",
    "/var/run/docker.sock:/var/run/docker.sock",
    "-e",
    "GENESIS_TEST_SANDBOX_IMAGE_ID=" + img,
    "-e",
    "GENESIS_SANDBOX_IMAGE_ID=" + img,
    "genesis-checks:862889",
    "python",
    "-B",
    "-c",
    bridge,
    "c156.py",
]

if not sys.stdin.isatty():
    raise SystemExit("Use a private terminal.")

key = getpass.getpass("Qwen credential: ")
if not key.startswith("sk-ws-"):
    raise SystemExit("Requires workspace credentials.")
log = Path(
    subprocess.check_output(
        ["git", "rev-parse", "--git-path", "q155-usage.jsonl"], text=True
    ).strip()
)
used = (
    sum(json.loads(line)["total"] for line in log.read_text().splitlines())
    if log.exists()
    else 0
)
halt = False


def cloud(body):
    global used, halt
    marker, unit, rule, negative, positions = json.loads(body)
    clean = re.sub(r"/\*.*?\*/", "", unit)
    if (
        len(rule) > 240
        or len(clean) > 400
        or re.search(r'["\'@#]|//|sk-|[A-Za-z0-9]{24}', clean)
        or marker not in clean
    ):
        print("BLOCKED", flush=True)
        return 403, b""
    if not isinstance(positions, list) or not all(
        type(x) is int and 0 < x <= 20 for x in positions
    ):
        return 403, b""
    if marker not in (
        "int remainder(",
        "func Normalize",
        "int Clamp(",
        "bool normalize",
        "def normalize",
        "def nonzero",
        "value: number",
        "function normalize",
    ):
        return 403, b""
    instructions = (
        'Return JSON {"lines":["..."],"explanation":"brief"}. In lines return ONLY the '
        "complete replacement statements for numbered lines "
        + str(positions)
        + " in that order, one string each. No numbers or indentation. "
        "Preserve language syntax and return keyword. " + rule
    )
    prompt = "\n".join(str(i + 1) + " " + s for i, s in enumerate(clean.splitlines()))
    payload = dict(
        model="qwen4-max",
        messages=[
            dict(role="system", content=instructions),
            dict(role="user", content=prompt),
        ],
        enable_thinking=False,
        response_format={"type": "json_object"},
        max_tokens=180,
        temperature=0,
    )
    if not permitted(used, halt, payload):
        return 429, b""
    print(prompt, rule)
    if input("Send this reviewed fixture to Singapore? [y/N] ") != "y":
        halt = True
        return 403, b""
    start = time.monotonic()
    c = http.client.HTTPSConnection("ap-southeast-1.maas.qwencloudapi.com", timeout=85)
    try:
        c.request(
            "POST",
            "/compatible-mode/v1/chat/completions",
            json.dumps(payload),
            {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        r = c.getresponse()
        raw = r.read()
        if r.status != 200:
            halt = True
            print("STOP", r.status, flush=True)
            return r.status, b""
        data = json.loads(raw)
        usage = data["usage"]
        used += usage["total_tokens"]
        entry = dict(
            label=hashlib.sha256(marker.encode()).hexdigest(),
            negative=negative,
            model=data["model"],
            total=usage["total_tokens"],
            input=usage["prompt_tokens"],
            output=usage["completion_tokens"],
            seconds=round(time.monotonic() - start, 3),
            response=hashlib.sha256(raw).hexdigest(),
        )
        with log.open("a") as out:
            print(json.dumps(entry), file=out)
        print(negative, used, data["model"], flush=True)
        return 200, raw
    finally:
        c.close()


p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True)
try:
    for line in p.stdout:
        method, path, data = json.loads(line)
        if (
            path
            not in {
                "GET": ("/health", "/props", "/v1/models"),
                "POST": ("/tokenize", "/apply-template", "/v1/chat/completions"),
            }[method]
        ):
            raise ValueError()
        body = base64.b64decode(data)
        if b"private-fixture-marker" in body:
            raise ValueError()
        if method != "POST" or path != "/v1/chat/completions":
            raise ValueError()
        status, reply = cloud(body)
        print(
            json.dumps([status, base64.b64encode(reply).decode()]),
            file=p.stdin,
            flush=True,
        )
    sys.exit(p.wait())
finally:
    p.stdin.close()
