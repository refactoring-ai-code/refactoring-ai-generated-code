"""Run the pinned Go commands inside the already isolated F06 guest."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryFile

GO = "/opt/genesis/gosdk/bin/go"
WORK = Path("/work")
PROFILE = Path("/opt/genesis/go-profile")
CACHE_SEED = Path("/opt/genesis/go-build-cache")
REPORT = WORK / ".genesis-go-results" / "go.json"
LIMIT = 176 * 1024
SDK = "go1.26.12"
ENV = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "HOME": "/tmp/home",
    "TMPDIR": "/tmp",
    "GOENV": "off",
    "GOTOOLCHAIN": "local",
    "GOWORK": "off",
    "GOPROXY": "off",
    "GOSUMDB": "off",
    "GOVCS": "*:off",
    "GOOS": "linux",
    "GOARCH": "amd64",
    "CGO_ENABLED": "0",
    "GOMAXPROCS": "2",
    "GOCACHE": "/work/.genesis-go-cache",
    "GOTMPDIR": "/work/.genesis-go-tmp",
    "GOMODCACHE": "/opt/genesis/go-modcache",
}


def run(*args):
    with TemporaryFile(dir="/tmp") as output:
        command = subprocess.run(
            [GO, *args],
            cwd=WORK,
            env=ENV,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            check=False,
        )
        output.seek(0)
        data = output.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("GO_TOOL_OUTPUT_LIMIT")
    return command.returncode, data


def emit(report, code):
    content = json.dumps(report, ensure_ascii=True, separators=(",", ":")).encode()
    if len(content) > LIMIT:
        return 1
    REPORT.parent.mkdir(mode=0o700)
    REPORT.write_bytes(content)
    return code


def vet_report(data, code):
    # Go places package markers on their own lines before each JSON object.
    text = "\n".join(line for line in data.decode().splitlines() if not line.startswith("# "))
    count = 0
    try:
        decoder = json.JSONDecoder()
        while text.strip():
            report, stop = decoder.raw_decode(text.lstrip())
            text = text.lstrip()[stop:]
            count += sum(len(issues) for rules in report.values() for issues in rules.values())
        status = "DIAGNOSTICS" if count else "PASSED" if code == 0 else "UNVERIFIED"
    except (AttributeError, TypeError, ValueError):
        count, status = None, "UNVERIFIED"
    return {"status": status, "count": count, "sha256": hashlib.sha256(data).hexdigest()}


def seed_cache():
    """Use image-owned cache entries while leaving room for workspace compilation."""
    cache = Path(ENV["GOCACHE"])
    for folder, _, names in os.walk(CACHE_SEED):
        destination = cache / Path(folder).relative_to(CACHE_SEED)
        destination.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in names:
            if name.endswith(("-a", "-d")):
                (destination / name).symlink_to(Path(folder) / name)


def main(operation):
    report = {"operation": operation}
    try:
        Path(ENV["GOTMPDIR"]).mkdir(mode=0o700)
        if not Path(GO).is_file():
            return emit({**report, "reason": "GO_SDK_UNAVAILABLE"}, 1)
        seed_cache()
        version, text = run("version")
        if version or text.strip() != f"go version {SDK} linux/amd64".encode():
            return emit({**report, "reason": "GO_SDK_UNAVAILABLE"}, 1)
        report["sdk"] = SDK
        if any(
            (WORK / name).read_bytes() != (PROFILE / name).read_bytes()
            for name in ("go.mod", "go.sum")
        ):
            return emit({**report, "reason": "GO_MODULE_NETWORK_REQUIRED"}, 1)
        verified, _ = run("mod", "verify")
        if verified:
            return emit({**report, "reason": "GO_OFFLINE_MODULE_UNAVAILABLE"}, 1)
        if operation == "build":
            code, data = run("build", "-p=2", "-mod=readonly", "./...")
            report["build"] = "FAILED" if code else "PASSED"
            report["build_sha256"] = hashlib.sha256(data).hexdigest()
            if not code:
                vet, diagnostics = run("vet", "-p=2", "-mod=readonly", "-json", "./...")
                report["vet"] = vet_report(diagnostics, vet)
            return emit(report, int(bool(code)))
        coverage = WORK / ".genesis-go.cover"
        code, output = run(
            "test",
            "-p=2",
            "-mod=readonly",
            "-vet=off",
            "-count=1",
            "-json",
            "-covermode=count",
            f"-coverprofile={coverage}",
            "./...",
        )
        if code and b"no space left on device" in output:
            return emit({**report, "reason": "GO_SANDBOX_STORAGE_LIMIT"}, 1)
        report["test_exit"] = code
        report["events"] = []
        for line in output.splitlines():
            if not line.startswith(b"{"):
                continue
            event = json.loads(line)
            if event.get("Action") == "build-fail":
                return emit({**report, "reason": "GO_TEST_BUILD_UNVERIFIED"}, 1)
            if event.get("Action") in {"run", "pass", "fail", "skip"}:
                report["events"].append([event.get(key) for key in ("Action", "Package", "Test")])
        if coverage.exists():
            with coverage.open("r", encoding="ascii") as stream:
                report["coverage"] = stream.read(LIMIT + 1)
        return emit(report, int(bool(code)))
    except FileNotFoundError:
        return emit({**report, "reason": "GO_SDK_OR_MODULE_INPUT_UNAVAILABLE"}, 1)
    except (OSError, TypeError, ValueError):
        return emit({**report, "reason": "GO_TOOL_OUTPUT_UNVERIFIED"}, 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if sys.argv[1:] in (["build"], ["test"]) else 1)
