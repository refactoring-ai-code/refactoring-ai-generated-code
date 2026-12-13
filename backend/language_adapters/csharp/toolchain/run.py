"""Run the fixed, offline C# profile inside the approved sandbox image."""

import base64
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

DOTNET = "/opt/genesis/dotnet/dotnet"
TOOLCHAIN = Path("/opt/genesis/csharp")
RESULTS = Path("/work/.genesis-csharp-results")
RUNTIME_DIR = Path("/tmp/home/run")
MAX_FILE = 80 * 1024
SDK = "10.0.405"


def command(args, *, capture=False):
    env = {
        **os.environ,
        "DOTNET_CLI_HOME": os.environ["HOME"],
        "XDG_RUNTIME_DIR": str(RUNTIME_DIR),
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_NOLOGO": "1",
        "DOTNET_GENERATE_ASPNET_CERTIFICATE": "false",
        "DOTNET_PROCESSOR_COUNT": "1",
        "DOTNET_EnableDiagnostics": "0",
        "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT": "1",
        "DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER": "1",
        "MSBUILDDISABLENODEREUSE": "1",
        "NUGET_PACKAGES": "/work/.nuget",
    }
    return subprocess.run(
        [DOTNET, *args],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.STDOUT if capture else subprocess.DEVNULL,
        check=False,
    )


def report_bytes(path):
    try:
        if path.resolve(strict=True) != path or not stat.S_ISREG(path.lstat().st_mode):
            return None
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None
            data = stream.read(MAX_FILE + 1)
        return base64.b64encode(data).decode("ascii") if 0 < len(data) <= MAX_FILE else None
    except OSError:
        return None


def execute(operation, facts):
    try:
        sdk = command(["--version"], capture=True)
    except OSError:
        return "DOTNET_SDK_UNAVAILABLE"
    if sdk.returncode or sdk.stdout.strip() != SDK.encode():
        return "DOTNET_SDK_UNAVAILABLE"
    facts["sdk"] = SDK
    restore = command(
        [
            "restore",
            "Fixture.csproj",
            "--locked-mode",
            "--disable-build-servers",
            "--disable-parallel",
            "-m:1",
            "--configfile",
            str(TOOLCHAIN / "Offline.Config"),
            "-p:NuGetAudit=false",
            "-p:RestoreFallbackFolders=/opt/genesis/nuget",
            "--verbosity",
            "quiet",
        ],
        capture=True,
    )
    if restore.returncode:
        # Retain only tool codes. Build output can contain submitted source.
        facts["restore_codes"] = sorted(
            {
                match.decode("ascii")
                for match in re.findall(rb"\b(?:NU|MSB|NETSDK)[0-9]{4}\b", restore.stdout)
            }
        )
        facts["restore_exceptions"] = sorted(
            {
                match.decode("ascii")
                for match in re.findall(
                    rb"\b(?:System|Microsoft)(?:\.[A-Za-z0-9_]+)+Exception\b", restore.stdout
                )
            }
        )[:8]
        facts["restore_frames"] = list(
            dict.fromkeys(
                match.decode("ascii")
                for match in re.findall(
                    rb"(?m)^\s+at ((?:System|Microsoft|NuGet)[.][A-Za-z0-9_.+<>]+`?[0-9]*)\(",
                    restore.stdout,
                )
            )
        )[:10]
        facts["restore_assemblies"] = sorted(
            {
                name.decode("ascii")
                for name in re.findall(
                    rb"File name: '((?:System|Microsoft|NuGet)[.][A-Za-z0-9_.-]{1,90})(?:,|')",
                    restore.stdout,
                )
            }
        )[:8]
        diagnostics = {
            "PERMISSION_DENIED": b"permission denied",
            "READ_ONLY": b"read-only file system",
            "FILE_MISSING": b"no such file or directory",
            "ASSEMBLY_MISSING": b"could not load file or assembly",
            "DEVICE_PATH": b"/dev/",
            "PROC_PATH": b"/proc/",
            "NO_SPACE": b"no space left on device",
            "NOT_SUPPORTED": b"operation not supported",
            "TEMP_PATH": b"/tmp/",
            "MSBUILD_DEBUG_LOG_PATH": b"path '/logs'",
            "NATIVE_IPC": b"System.IO.Pipes",
        }
        facts["restore_diagnostics"] = [
            key for key, marker in diagnostics.items() if marker.lower() in restore.stdout.lower()
        ]
        return "NUGET_RESTORE_UNAVAILABLE"
    build = command(
        [
            "build",
            "Fixture.csproj",
            "-c",
            "Release",
            "--no-restore",
            "--disable-build-servers",
            "-p:UseSharedCompilation=false",
            "-m:1",
        ]
    )
    facts["build"] = "FAILED" if build.returncode else "PASSED"
    if build.returncode:
        return "BUILD_FAILED"
    if operation == "build":
        return "BUILD_PASSED"
    test = command(
        [
            "test",
            "Fixture.csproj",
            "-c",
            "Release",
            "--no-build",
            "--no-restore",
            "--settings",
            str(TOOLCHAIN / "coverage.runsettings"),
            "--collect",
            "XPlat Code Coverage",
            "--results-directory",
            str(RESULTS),
            "--logger",
            "trx;LogFileName=results.trx",
        ]
    )
    facts["test_exit"] = test.returncode
    facts["trx"] = report_bytes(RESULTS / "results.trx")
    reports = list(RESULTS.glob("*/coverage.cobertura.xml"))
    facts["coverage"] = report_bytes(reports[0]) if len(reports) == 1 else None
    return "TEST_REPORTED"


def main():
    (operation,) = sys.argv[1:]
    if operation not in ("build", "test"):
        return 1
    RESULTS.mkdir(mode=0o700)
    # The patched Linux runtime stores named mutexes here. The worker UID
    # has no persistent profile in the read-only image.
    RUNTIME_DIR.mkdir(mode=0o700)
    facts = {"operation": operation}
    facts["status"] = execute(operation, facts)
    # Refuse a replaced result directory. The supervisor independently checks
    # report type, byte limits, exit status, and every staged input hash.
    if RESULTS.resolve(strict=True) != RESULTS or not stat.S_ISDIR(RESULTS.lstat().st_mode):
        return 1
    with (RESULTS / "csharp.json").open("x", encoding="utf-8") as stream:
        json.dump(facts, stream, separators=(",", ":"))
    return int(facts["status"] != "BUILD_PASSED" and facts.get("test_exit") != 0)


if __name__ == "__main__":
    sys.exit(main())
