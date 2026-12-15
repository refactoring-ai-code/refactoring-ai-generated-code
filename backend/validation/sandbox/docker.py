"""Trusted Docker adapter. The sandbox never receives this worker's socket or environment."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4

from backend.core.schemas.models import ExecutionStatus
from backend.core.schemas.validation import canonical_sha256

from .reports import JavaReports, PythonReports, decode_java_reports, decode_python_reports

ReportProfile = Literal["java", "python", "jsts", "csharp", "go", "cpp"]

_IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
_CONTAINER = re.compile(r"[0-9a-f]{64}")
_ENTRYPOINT = ["/usr/local/bin/python", "-IB", "/opt/genesis/runner.py"]
_MEMORY = 512 * 1024 * 1024
_PIDS = 64
_CPU = 1_000_000_000
_TMPFS = {
    "/work": "rw,nosuid,nodev,exec,size=134217728,mode=1777",
    "/tmp": "rw,nosuid,nodev,noexec,size=33554432,mode=1777",
}
_ULIMITS = {"cpu": (30, 31), "core": (0, 0), "nofile": (128, 128)}
_IMAGE_ENV = {"PATH", "LANG", "GPG_KEY", "PYTHON_VERSION", "PYTHON_SHA256"}
_CONTROL_TIMEOUT = 10
_ATTACH_TIMEOUT = 57

_GUEST_RESULT: dict[int, tuple[ExecutionStatus, str]] = {
    0: ("COMPLETED", "COMMAND_EXITED_ZERO"),
    20: ("FAILED", "COMMAND_EXITED_NONZERO"),
    21: ("FAILED", "TIMEOUT"),
    22: ("FAILED", "CPU_LIMIT"),
    23: ("FAILED", "MEMORY_LIMIT"),
    24: ("FAILED", "PROCESS_LIMIT"),
    25: ("FAILED", "FROZEN_TEST_INTEGRITY"),
    26: ("UNAVAILABLE", "COMMAND_UNAVAILABLE"),
    27: ("FAILED", "BACKGROUND_PROCESSES"),
    30: ("UNAVAILABLE", "SANDBOX_UNSAFE"),
    31: ("NOT_RUN", "INVALID_WORKSPACE_INPUT"),
}


@dataclass(frozen=True)
class RuntimeResult:
    status: ExecutionStatus
    reason: str
    engine_version: str | None = None
    environment_sha256: str | None = None
    container_exit_code: int | None = None
    duration_ms: int | None = None
    image_id: str | None = None
    java_reports: JavaReports | None = field(default=None, repr=False)
    report_status: Literal["NOT_REQUESTED", "UNAVAILABLE", "INVALID", "COLLECTED"] = (
        "NOT_REQUESTED"
    )
    python_reports: PythonReports | None = field(default=None, repr=False)
    jsts_report: bytes | None = field(default=None, repr=False)
    csharp_report: bytes | None = field(default=None, repr=False)
    go_report: bytes | None = field(default=None, repr=False)
    cpp_report: bytes | None = field(default=None, repr=False)


class RuntimeUnavailable(Exception):
    pass


def _control(docker: list[str], *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [*docker, *args],
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": os.defpath},
        timeout=_CONTROL_TIMEOUT,
    )


def _query(docker: list[str], *args: str) -> dict:
    result = _control(docker, *args, "--format", "{{json .}}")
    if result.returncode != 0 or len(result.stdout) > 1024 * 1024:
        raise RuntimeUnavailable
    value = json.loads(result.stdout)
    if not isinstance(value, dict):
        raise RuntimeUnavailable
    return value


def _create(docker: list[str], image: str, name: str, args: list[str], limits: dict) -> str:
    ulimits = [arg for key, pair in limits.items() for arg in
               ("--ulimit", f"{key}={pair[0]}:{pair[1]}")]
    result = _control(
        docker, "container", "create", "--name", name,
        "--pull", "never", "--interactive", "--no-healthcheck", "--init=false",
        "--user", "65532:65532",
        "--workdir", "/work", "--entrypoint", _ENTRYPOINT[0],
        "--network", "none", "--ipc", "none", "--cgroupns", "private",
        "--runtime", "runc", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true", "--log-driver", "none",
        "--cpus", "1", "--memory", str(_MEMORY), "--memory-swap", str(_MEMORY),
        "--pids-limit", str(_PIDS),
        "--tmpfs", "/work:" + _TMPFS["/work"], "--tmpfs", "/tmp:" + _TMPFS["/tmp"],
        *ulimits, "--label", "org.genesis.sandbox=" + name, image, *args,
    )
    container = result.stdout.decode("ascii").strip()
    if result.returncode != 0 or not _CONTAINER.fullmatch(container):
        raise RuntimeUnavailable
    return container


def _verify_container(state: dict, image: dict, name: str, args: list[str],
                      expected_limits: dict) -> dict:
    host = state["HostConfig"]
    config = state["Config"]
    required = {
        "NetworkMode": "none", "IpcMode": "none", "CgroupnsMode": "private",
        "Runtime": "runc", "ReadonlyRootfs": True, "Privileged": False,
        "NanoCpus": _CPU, "Memory": _MEMORY, "MemorySwap": _MEMORY,
        "PidsLimit": _PIDS, "CapDrop": ["ALL"], "Tmpfs": _TMPFS,
    }
    prohibited = (
        "Binds", "Mounts", "VolumesFrom", "Devices", "DeviceRequests", "DeviceCgroupRules",
        "CapAdd", "GroupAdd", "PortBindings", "PublishAllPorts", "Links", "ExtraHosts",
        "OomKillDisable", "AutoRemove", "Init", "PidMode", "UTSMode", "UsernsMode", "CgroupParent",
    )
    limits = {item["Name"]: (item["Soft"], item["Hard"]) for item in host["Ulimits"]}
    if not (
        all(host.get(key) == value for key, value in required.items())
        and not any(host.get(key) for key in prohibited)
        and limits == expected_limits
        and host["SecurityOpt"] == ["no-new-privileges:true"]
        and host["LogConfig"]["Type"] == "none"
        and host["RestartPolicy"]["Name"] in {"", "no"}
        and state["State"]["Status"] == "created"
        and state["Image"] == image["Id"]
        and state["Path"] == _ENTRYPOINT[0]
        and state["Args"] == args
        and config["User"] == "65532:65532"
        and config["WorkingDir"] == "/work"
        and config["OpenStdin"] is True
        and config["Tty"] is False
        and not config.get("Volumes")
        and (config.get("Healthcheck") or {}).get("Test") == ["NONE"]
        and config["Labels"]["org.genesis.sandbox"] == name
        and (config.get("Env") or []) == (image["Config"].get("Env") or [])
        and set(state["NetworkSettings"]["Networks"] or {}) <= {"none"}
        and all(
            item["Type"] == "tmpfs" and item["Destination"] in _TMPFS and not item.get("Source")
            for item in (state.get("Mounts") or [])
        )
    ):
        raise RuntimeUnavailable
    return required


def _remove(docker: list[str], name: str, container: str | None) -> bool:
    try:
        if container is None:
            probe = _control(
                docker, "container", "ls", "--all", "--no-trunc",
                "--filter", "label=org.genesis.sandbox=" + name, "--format", "{{.ID}}",
            )
            if probe.returncode != 0:
                return False
            ids = probe.stdout.decode("ascii").splitlines()
            if not ids:
                return True
            if len(ids) != 1 or not _CONTAINER.fullmatch(ids[0]):
                return False
            container = ids[0]
        return _control(docker, "container", "rm", "--force", container).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


class DockerSandbox:
    """Only a locally prebuilt, operator-approved immutable image may be used."""

    def __init__(self, image_id: str | None):
        self.image_id = image_id

    def execute(
        self, payload: bytes, *, collect_java_reports: bool = False,
        collect_python_reports: bool = False, collect_jsts_reports: bool = False,
        collect_csharp_reports: bool = False, collect_go_reports: bool = False,
        collect_cpp_reports: bool = False,
    ) -> RuntimeResult:
        if sum((collect_java_reports, collect_python_reports, collect_jsts_reports,
                collect_csharp_reports, collect_go_reports, collect_cpp_reports)) > 1:
            return RuntimeResult("NOT_RUN", "INVALID_WORKSPACE_INPUT")
        profile: ReportProfile | None = None
        if collect_java_reports:
            profile = "java"
        elif collect_python_reports:
            profile = "python"
        elif collect_jsts_reports:
            profile = "jsts"
        elif collect_csharp_reports:
            profile = "csharp"
        elif collect_go_reports:
            profile = "go"
        elif collect_cpp_reports:
            profile = "cpp"
        cli = shutil.which("docker", path="/usr/local/bin:/usr/bin:/bin")
        if (
            sys.platform != "linux" or not cli or not self.image_id
            or not _IMAGE.fullmatch(self.image_id)
        ):
            return RuntimeResult("UNAVAILABLE", "SANDBOX_UNAVAILABLE")
        try:
            if not Path("/var/run/docker.sock").is_socket():
                return RuntimeResult("UNAVAILABLE", "SANDBOX_UNAVAILABLE")
            with TemporaryDirectory(prefix="genesis-docker-config-") as config:
                docker = [cli, "--config", config, "--host", "unix:///var/run/docker.sock"]
                return self._run(docker, self.image_id, payload, profile)
        except (OSError, ValueError, KeyError, TypeError, RuntimeUnavailable,
                subprocess.SubprocessError):
            return RuntimeResult("UNAVAILABLE", "SANDBOX_UNAVAILABLE")

    def _run(
        self, docker: list[str], image_id: str, payload: bytes, profile: ReportProfile | None,
    ) -> RuntimeResult:
        info = _query(docker, "info")
        if not (
            info.get("OSType") == "linux" and info.get("CgroupVersion") == "2"
            and "name=seccomp,profile=builtin" in (info.get("SecurityOptions") or [])
        ):
            return RuntimeResult("UNAVAILABLE", "SANDBOX_UNSAFE")
        version = info["ServerVersion"]
        if not isinstance(version, str) or not re.fullmatch(r"[0-9A-Za-z.+_-]{1,64}", version):
            raise RuntimeUnavailable
        image = _query(docker, "image", "inspect", image_id)
        env = image["Config"].get("Env") or []
        if (
            image["Id"] != image_id or image["Os"] != "linux" or image["Config"].get("Volumes")
            or any(item.partition("=")[0] not in _IMAGE_ENV for item in env)
        ):
            return RuntimeResult("UNAVAILABLE", "SANDBOX_UNSAFE", version)
        name = "genesis-sandbox-" + uuid4().hex
        container = None
        environment = None
        try:
            guest_profile = [f"--{profile}"] if profile in {"csharp", "go", "cpp"} else []
            args = _ENTRYPOINT[1:] + guest_profile
            limits = _ULIMITS | ({"nofile": (256, 256)} if profile == "csharp" else {})
            container = _create(docker, image_id, name, args, limits)
            effective = _verify_container(_query(docker, "container", "inspect", container),
                                          image, name, args, limits)
            environment = canonical_sha256({
                "engine": version, "kernel": info["KernelVersion"], "image": image_id,
                "settings": effective,
                "ulimits": {key: list(pair) for key, pair in limits.items()},
                "workload_seconds": 45,
                "attach_seconds": _ATTACH_TIMEOUT, "seccomp": "builtin",
            })
            result = self._attach(
                docker, container, payload, version, environment, image_id, profile,
            )
        except (OSError, ValueError, KeyError, TypeError, RuntimeUnavailable,
                subprocess.SubprocessError):
            result = RuntimeResult("UNAVAILABLE", "SANDBOX_UNAVAILABLE", version, environment)
        finally:
            removed = _remove(docker, name, container)
        if not removed:
            return RuntimeResult("UNAVAILABLE", "SANDBOX_CLEANUP_FAILED", version, environment)
        return result

    @staticmethod
    def _attach(
        docker: list[str], container: str, payload: bytes, version: str, environment: str,
        image_id: str, profile: ReportProfile | None,
    ) -> RuntimeResult:
        started = time.monotonic()
        try:
            attached = subprocess.run(
                [*docker, "container", "start", "--attach", "--interactive", container],
                input=payload,
                stdout=subprocess.PIPE if profile else subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={"PATH": os.defpath},
                check=False,
                timeout=_ATTACH_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            duration = round((time.monotonic() - started) * 1000)
            return RuntimeResult("INCOMPLETE", "SANDBOX_DEADLINE", version, environment,
                                 duration_ms=duration, image_id=image_id)

        duration = round((time.monotonic() - started) * 1000)
        state = _query(docker, "container", "inspect", container)["State"]
        if state["Status"] != "exited" or state.get("Error"):
            return RuntimeResult("UNAVAILABLE", "SANDBOX_UNAVAILABLE", version, environment)
        code = state["ExitCode"]
        if type(code) is not int:
            raise RuntimeUnavailable
        status, reason = (
            ("FAILED", "MEMORY_LIMIT")
            if state["OOMKilled"]
            else _GUEST_RESULT.get(code, ("UNAVAILABLE", "SANDBOX_UNAVAILABLE"))
        )
        result = RuntimeResult(status, reason, version, environment, code, duration, image_id)
        if profile is None:
            return result
        if code not in (0, 20) or not attached.stdout:
            return replace(result, report_status="UNAVAILABLE")
        if profile == "csharp":
            if len(attached.stdout) > 256 * 1024:
                return replace(result, report_status="INVALID")
            return replace(result, csharp_report=attached.stdout, report_status="COLLECTED")
        if profile == "go":
            if len(attached.stdout) > 176 * 1024:
                return replace(result, report_status="INVALID")
            return replace(result, go_report=attached.stdout, report_status="COLLECTED")
        if profile == "cpp":
            if len(attached.stdout) > 256 * 1024:
                return replace(result, report_status="INVALID")
            return replace(result, cpp_report=attached.stdout, report_status="COLLECTED")
        if profile == "jsts":
            if len(attached.stdout) > 256 * 1024:
                return replace(result, report_status="INVALID")
            return replace(result, jsts_report=attached.stdout, report_status="COLLECTED")
        try:
            if profile == "java":
                reports = decode_java_reports(attached.stdout)
                return replace(result, java_reports=reports, report_status="COLLECTED")
            python_reports = decode_python_reports(attached.stdout)
        except ValueError:
            return replace(result, report_status="INVALID")
        return replace(result, python_reports=python_reports, report_status="COLLECTED")
