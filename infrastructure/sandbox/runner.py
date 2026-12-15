"""PID 1 for the sandbox image. Exit codes are consumed by the trusted worker."""

import base64
import ctypes
import errno
import hashlib
import json
import os
import re
import resource
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

PR_SET_DUMPABLE = 4
WORK = Path("/work")
CGROUP = Path("/sys/fs/cgroup")
MAX_INPUT = 12 * 1024 * 1024
MAX_SOURCE = 8 * 1024 * 1024
UID = 65532
REPORT_ROOT = "experiments/original-ai-code/java-inventory-v0/target"
PYTHON_REPORT_ROOT = ".genesis-python-results"
JSTS_REPORT_ROOT = ".genesis-jsts-results"
CSHARP_REPORT_ROOT = ".genesis-csharp-results"
GO_REPORT_ROOT = ".genesis-go-results"
CPP_REPORT_ROOT = ".genesis-cpp-results"
REPORT_NAME = re.compile(r"TEST-[A-Za-z0-9_.-]{1,160}\.xml")
MAX_REPORTS = 32
MAX_REPORT_BYTES = 256 * 1024
MAX_REPORT_TOTAL = 512 * 1024
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

COMMAND_FAILED = 20
WALL_LIMIT = 21
CPU_LIMIT = 22
MEMORY_LIMIT = 23
PROCESS_LIMIT = 24
FROZEN_CHANGED = 25
TOOL_UNAVAILABLE = 26
BACKGROUND_PROCESSES = 27
UNSAFE = 30
INVALID_INPUT = 31


def _tmpfs_is_bounded():
    mounts = {}
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        before, after = line.split(" - ", 1)
        fields = before.split()
        mounts[fields[4]] = (after.split()[0], set(fields[5].split(",")))

    for name, capacity, noexec in (("/work", 128 << 20, False), ("/tmp", 32 << 20, True)):
        kind, flags = mounts[name]
        usage = os.statvfs(name)
        if (
            kind != "tmpfs" or not {"nosuid", "nodev", "rw"} <= flags
            or ("noexec" in flags) != noexec
            or not 0 < usage.f_blocks * usage.f_frsize <= capacity
        ):
            return False
    return True


def _isolated(csharp=False):
    nofile = 256 if csharp else 128
    status = dict(
        line.split(":\t", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":\t" in line
    )
    if not (
        os.getpid() == 1
        and os.getresuid() == (UID,) * 3
        and os.getresgid() == (UID,) * 3
        and all(group == UID for group in os.getgroups())
        and status["Seccomp"] == "2"
        and status["NoNewPrivs"] == "1"
        and all(int(status[name], 16) == 0 for name in (
            "CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb",
        ))
        and {path.name for path in Path("/sys/class/net").iterdir()} == {"lo"}
        and not any(os.path.lexists(path) for path in (
            "/run/docker.sock", "/var/run/docker.sock", "/run/secrets", "/var/run/secrets",
        ))
        and os.statvfs("/").f_flag & os.ST_RDONLY
        and _tmpfs_is_bounded()
        and resource.getrlimit(resource.RLIMIT_CPU) == (30, 31)
        and resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
        and resource.getrlimit(resource.RLIMIT_NOFILE) == (nofile, nofile)
    ):
        return False
    quota, period = map(int, (CGROUP / "cpu.max").read_text().split())
    if quota != period or period <= 0:
        return False
    if any(
        int((CGROUP / name).read_text()) != expected
        for name, expected in (("memory.max", 512 * 1024 * 1024), ("memory.swap.max", 0),
                               ("pids.max", 64))
    ):
        return False
    # A VM socket is outside the container's IP network namespace.
    try:
        with socket.socket(socket.AF_VSOCK, socket.SOCK_STREAM):
            return False
    except OSError as error:
        return error.errno in {errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT, errno.ENODEV}


def _path(name):
    parts = name.split("/")
    if any(part in {"", ".", ".."} for part in parts) or "\\" in name or "\0" in name:
        raise ValueError("Invalid workspace path")
    return parts


def _read_request():
    (length,) = struct.unpack("!I", sys.stdin.buffer.read(4))
    if not 0 < length <= MAX_INPUT:
        raise ValueError("Invalid message length")
    data = sys.stdin.buffer.read(length)
    if len(data) != length:
        raise ValueError("Incomplete workspace message")
    request = json.loads(data)
    files = request["files"]
    if not isinstance(files, dict) or not 0 < len(files) <= 256:
        raise ValueError("Invalid workspace")
    total = 0
    for name, encoded in files.items():
        file = WORK.joinpath(*_path(name))
        data = base64.b64decode(encoded, validate=True)
        total += len(data)
        if total > MAX_SOURCE:
            raise ValueError("Workspace too large")
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with file.open("xb") as stream:
            stream.write(data)

    argv = request["argv"]
    frozen = request["frozen"]
    if (
        not isinstance(argv, list) or not 0 < len(argv) <= 64
        or not all(isinstance(arg, str) and "\0" not in arg for arg in argv)
        or not argv[0] or not isinstance(frozen, dict) or not frozen.keys() <= files.keys()
    ):
        raise ValueError("Invalid command or frozen inventory")
    profiles = tuple(request.get(name, False) for name in (
        "java_reports", "python_reports", "jsts_reports",
        "csharp_reports", "go_reports", "cpp_reports",
    ))
    if any(type(item) is not bool for item in profiles) or sum(profiles) > 1:
        raise ValueError("Invalid report profile")
    return argv, frozen, *profiles


def _unchanged(frozen):
    # Never follow workspace links or open a special file while checking original bytes.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    for name, digest in frozen.items():
        parts = _path(name)
        parent = os.open(WORK, flags | os.O_DIRECTORY)
        try:
            for part in parts[:-1]:
                child = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
                os.close(parent)
                parent = child
            with os.fdopen(os.open(parts[-1], flags, dir_fd=parent), "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    return False
                data = stream.read(MAX_SOURCE + 1)
                if len(data) > MAX_SOURCE or hashlib.sha256(data).hexdigest() != digest:
                    return False
        except OSError:
            return False
        finally:
            os.close(parent)
    return True


@contextmanager
def _report_directory(name):
    parent = os.open(WORK, READ_FLAGS | os.O_DIRECTORY)
    try:
        for part in _path(name):
            child = os.open(part, READ_FLAGS | os.O_DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
        yield parent
    finally:
        os.close(parent)


def _report_bytes(parent, name, limit):
    with os.fdopen(os.open(name, READ_FLAGS, dir_fd=parent), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Report is not a regular file")
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Report exceeds its byte limit")
        return data


def _java_reports():
    junit = {}
    remaining = MAX_REPORT_TOTAL
    try:
        with _report_directory(f"{REPORT_ROOT}/surefire-reports") as directory:
            with os.scandir(directory) as entries:
                for index, entry in enumerate(entries):
                    if index >= 256:
                        raise ValueError("Report directory exceeds its entry limit")
                    if REPORT_NAME.fullmatch(entry.name):
                        if len(junit) == MAX_REPORTS:
                            raise ValueError("Too many Surefire reports")
                        data = _report_bytes(directory, entry.name, min(remaining, MAX_REPORT_BYTES))
                        junit[entry.name] = base64.b64encode(data).decode("ascii")
                        remaining -= len(data)
    except FileNotFoundError:
        if junit:
            raise

    jacoco = None
    try:
        with _report_directory(f"{REPORT_ROOT}/site/jacoco") as directory:
            data = _report_bytes(directory, "jacoco.xml", min(remaining, MAX_REPORT_BYTES))
            jacoco = base64.b64encode(data).decode("ascii")
    except FileNotFoundError:
        pass
    return {"junit": junit, "jacoco": jacoco}


def _python_reports():
    with _report_directory(PYTHON_REPORT_ROOT) as directory:
        test = _report_bytes(directory, "pytest.json", MAX_REPORT_BYTES)
        try:
            coverage = _report_bytes(directory, "coverage.json", MAX_REPORT_BYTES)
        except FileNotFoundError:
            coverage = None
        return {
            "pytest": base64.b64encode(test).decode("ascii"),
            "coverage": base64.b64encode(coverage).decode("ascii") if coverage else None,
        }


def _counters():
    memory = dict(line.split() for line in (CGROUP / "memory.events").read_text().splitlines())
    pids = dict(line.split() for line in (CGROUP / "pids.events").read_text().splitlines())
    return int(memory["oom"]), int(pids["max"])


def _remaining_processes():
    deadline = time.monotonic() + 0.25
    while True:
        try:
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            return False
        if time.monotonic() >= deadline:
            return True
        time.sleep(0.01)


def _execute(argv, frozen):
    memory_before, pids_before = _counters()
    home = Path("/tmp/home")
    home.mkdir(mode=0o700)
    environment = {
        "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home),
        "TMPDIR": "/tmp", "LANG": "C.UTF-8",
    }
    if argv[0] == "/usr/local/bin/mvn":
        # The Maven process and the Surefire JVM share the existing resource limits.
        environment["JDK_JAVA_OPTIONS"] = "-XX:ActiveProcessorCount=1 -XX:+UseSerialGC -Xmx160m"
    try:
        command = subprocess.Popen(
            argv,
            cwd=WORK,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except (FileNotFoundError, PermissionError):
        return TOOL_UNAVAILABLE
    except OSError as error:
        if error.errno == errno.EAGAIN and _counters()[1] > pids_before:
            return PROCESS_LIMIT
        raise

    timed_out = False
    background = False
    try:
        code = command.wait(timeout=45)
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        try:
            os.killpg(command.pid, signal.SIGKILL)
            background = not timed_out
        except ProcessLookupError:
            pass
        command.wait(timeout=1)

    remaining = _remaining_processes()
    memory_after, pids_after = _counters()
    if remaining or background:
        return BACKGROUND_PROCESSES
    if not _unchanged(frozen):
        return FROZEN_CHANGED
    if memory_after > memory_before:
        return MEMORY_LIMIT
    if pids_after > pids_before:
        return PROCESS_LIMIT
    if timed_out:
        return WALL_LIMIT
    if code == -signal.SIGXCPU:
        return CPU_LIMIT
    return COMMAND_FAILED if code else 0


def _abort_input(signum, frame):
    raise TimeoutError("Sandbox input deadline expired")


def main():
    arguments = sys.argv[1:]
    if arguments not in ([], ["--csharp"], ["--go"], ["--cpp"]):
        return UNSAFE
    csharp = arguments == ["--csharp"]
    go = arguments == ["--go"]
    cpp = arguments == ["--cpp"]
    try:
        if not _isolated(csharp):
            return UNSAFE
        # Prevent the workload from opening the supervising process's descriptors.
        if ctypes.CDLL(None).prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
            return UNSAFE
    except (AttributeError, KeyError, OSError, ValueError):
        return UNSAFE

    signal.signal(signal.SIGALRM, _abort_input)
    signal.alarm(8)
    try:
        request = _read_request()
        (argv, frozen, java_reports, python_reports, jsts_reports,
         csharp_reports, go_reports, cpp_reports) = request
        if cpp_reports != cpp or (cpp and (
            argv[:-1] != ["/usr/local/bin/python", "-IB", "/opt/genesis/cpp/run.py"]
            or argv[-1] not in ("analyze", "build", "test")
        )):
            return INVALID_INPUT
        if go_reports != go or (go and (
            argv[:-1] != ["/usr/local/bin/python", "-IB", "/opt/genesis/go-profile/run.py"]
            or argv[-1] not in ("build", "test")
        )):
            return INVALID_INPUT
        if csharp_reports != csharp or (csharp and (
            argv[:-1] != ["/usr/local/bin/python", "-IB", "/opt/genesis/csharp/run.py"]
            or argv[-1] not in ("build", "test")
        )):
            return INVALID_INPUT
        if not _unchanged(frozen):
            return FROZEN_CHANGED
    except (KeyError, TypeError, ValueError, OSError, struct.error):
        return INVALID_INPUT
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, signal.SIG_DFL)

    try:
        code = _execute(argv, frozen)
        if csharp_reports and code in (0, COMMAND_FAILED):
            try:
                with _report_directory(CSHARP_REPORT_ROOT) as directory:
                    report = _report_bytes(directory, "csharp.json", MAX_REPORT_BYTES)
                    sys.stdout.buffer.write(report)
            except (OSError, ValueError):
                pass
        if go_reports and code in (0, COMMAND_FAILED):
            try:
                with _report_directory(GO_REPORT_ROOT) as directory:
                    sys.stdout.buffer.write(_report_bytes(directory, "go.json", 176 * 1024))
            except (OSError, ValueError):
                pass
        if cpp_reports and code in (0, COMMAND_FAILED):
            try:
                with _report_directory(CPP_REPORT_ROOT) as directory:
                    sys.stdout.buffer.write(_report_bytes(directory, "cpp.json", MAX_REPORT_BYTES))
            except (OSError, ValueError):
                pass
        if jsts_reports and code in (0, COMMAND_FAILED):
            try:
                with _report_directory(JSTS_REPORT_ROOT) as directory:
                    sys.stdout.buffer.write(_report_bytes(directory, "jsts.json", MAX_REPORT_BYTES))
            except (OSError, ValueError):
                pass
        if (java_reports or python_reports) and code in (0, COMMAND_FAILED):
            try:
                reports = _java_reports() if java_reports else _python_reports()
            except (OSError, ValueError):
                reports = None
            sys.stdout.write(json.dumps(reports, separators=(",", ":")))
        return code
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired):
        return UNSAFE


if __name__ == "__main__":
    sys.exit(main())
