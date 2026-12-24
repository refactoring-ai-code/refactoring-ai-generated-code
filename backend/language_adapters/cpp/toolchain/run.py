"""Trusted C++ entry point executed only by the F06 guest."""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

# -I removes the script directory. Admit only the image's trusted helper location.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from compilation import (  # noqa: E402
    ABI,
    CLANG_VERSION,
    CMAKE_VERSION,
    CPP_SUFFIXES,
    HEADER_SUFFIXES,
    PROFILE,
    QUALITY_RULE,
    CompilationUnavailable,
    compilation_units,
)

WORK = Path("/work")
REPORT = WORK / ".genesis-cpp-results"
BUILD = REPORT / "build"
CLANG = "/usr/bin/clang++-19"
TIDY = "/usr/bin/clang-tidy-19"
CMAKE = "/usr/bin/cmake"
CTEST = "/usr/bin/ctest"
COV = "/usr/bin/llvm-cov-19"
PROFDATA = "/usr/bin/llvm-profdata-19"
FUNCTIONS = {"FunctionDecl", "CXXMethodDecl", "CXXConstructorDecl", "CXXDestructorDecl"}
CALLS = {"CallExpr", "CXXMemberCallExpr", "CXXOperatorCallExpr"}
DIAGNOSTIC = re.compile(
    rf"^/work/(.+?):(\d+):(\d+): warning: .* \[{QUALITY_RULE}\]$", re.MULTILINE,
)


def run(*args, env=None, limit=12 * 1024 * 1024):
    with tempfile.TemporaryFile() as output:
        result = subprocess.run(
            args, cwd=WORK, stdout=output, stderr=subprocess.STDOUT, env=env, check=False,
        )
        if output.tell() > limit:
            raise ValueError("CPP_TOOL_OUTPUT_LIMIT")
        output.seek(0)
        return result.returncode, output.read()


def tool_version(exe, expected):
    code, raw = run(exe, "--version", limit=1024)
    if code or not re.search(rb"\bversion " + re.escape(expected.encode()) + rb"\b", raw):
        raise ValueError("CPP_TOOLCHAIN_VERSION_UNVERIFIED")
    return expected


def toolchain():
    code, target = run(CLANG, "-dumpmachine", limit=1024)
    if code or target.strip() != ABI.encode():
        raise ValueError("CPP_TOOLCHAIN_ABI_UNVERIFIED")
    return {
        "clang": tool_version(CLANG, CLANG_VERSION),
        "clang-tidy": tool_version(TIDY, CLANG_VERSION),
        "cmake": tool_version(CMAKE, CMAKE_VERSION),
        "ctest": tool_version(CTEST, CMAKE_VERSION),
        "llvm-cov": tool_version(COV, CLANG_VERSION),
        "llvm-profdata": tool_version(PROFDATA, CLANG_VERSION),
    }


def workspace_sources():
    return {
        path.relative_to(WORK).as_posix(): path.read_bytes()
        for path in WORK.rglob("*")
        if path.is_file() and path.suffix in CPP_SUFFIXES | HEADER_SUFFIXES
    }


def ast_records(root, unit, sources):
    """Keep Clang identities local to a translation unit and resolve only observed calls."""
    declarations, calls, definitions = {}, [], []
    current_path = unit
    uncertainties = set()

    def position(data):
        nonlocal current_path
        if "expansionLoc" in data or "spellingLoc" in data:
            uncertainties.add("macro expansion")
            return None
        if file_name := data.get("file"):
            current_path = file_name.removeprefix("/work/")
        if current_path in sources and "offset" in data and "tokLen" in data:
            return current_path, data["offset"], data["tokLen"]
        return None

    def reference(node):
        decl = node.get("referencedDecl", {})
        if decl.get("kind") in FUNCTIONS:
            return decl.get("id")
        if node.get("kind") == "MemberExpr":
            return node.get("referencedMemberDecl")
        for child in node.get("inner", []):
            if result := reference(child):
                return result
        return None

    def walk(node, owner=None, in_template=False):
        kind = node.get("kind")
        in_template = in_template or kind in {"FunctionTemplateDecl", "ClassTemplateDecl"}
        if in_template:
            uncertainties.add("template context")
        name = position(node.get("loc", {}))
        bounds = node.get("range", {})
        start = position(bounds.get("begin", {}))
        end = position(bounds.get("end", {}))
        if kind in FUNCTIONS and name and not node.get("isImplicit"):
            path, offset, width = name
            if width > 0 and offset + width <= len(sources[path]):
                key = node.get("mangledName") or f"{path}:{offset}"
                declarations[node["id"]] = (
                    key, path, node["name"], node.get("type", {}).get("qualType"),
                    offset, offset + width, in_template,
                )
                if (not in_template and start and end and start[0] == end[0] == path
                        and start[1] <= offset < end[1] < len(sources[path])
                        and sources[path][end[1]:end[1] + end[2]] == b"}"
                        and any(child.get("kind") == "CompoundStmt"
                                for child in node.get("inner", []))):
                    # Only free functions have unambiguous linkage here.
                    public = None
                    if kind == "FunctionDecl":
                        public = (node.get("storageClass") != "static"
                                  and "_GLOBAL__N_" not in key and node["name"] != "main")
                    definitions.append([key, path, start[1], end[1] + end[2], public])
                owner = node["id"]
        if kind in CALLS and owner in declarations:
            children = node.get("inner", [])
            target = reference(children[0]) if children and not in_template else None
            if start and end and start[0] == end[0]:
                calls.append((owner, target, start[0], start[1], end[1] + end[2]))
        for child in node.get("inner", []):
            walk(child, owner, in_template)

    walk(root)
    mapped = [
        (declarations[owner][0], declarations[target][0] if target in declarations else None,
         path, start, end)
        for owner, target, path, start, end in calls
    ]
    return list(declarations.values()), mapped, sorted(uncertainties), definitions


def analyze(config):
    sources = workspace_sources()
    units = compilation_units(
        {**sources, "compile_commands.json": (WORK / "compile_commands.json").read_bytes()},
        {path for path in sources if Path(path).suffix in CPP_SUFFIXES},
    )
    files = []
    for unit in units:
        source = str(WORK / unit.path)
        cmd = (*unit.flags, source)
        code, raw = run(CLANG, "-fsyntax-only", "-Xclang", "-ast-dump=json", *cmd)
        if code:
            reason = (
                "CPP_HEADER_UNAVAILABLE" if b"file not found" in raw else "CPP_SYNTAX_UNVERIFIED"
            )
            raise ValueError(reason)
        symbols, calls, uncertain, definitions = ast_records(json.loads(raw), unit.path, sources)
        if any(re.search(rb"(?m)^\s*#\s*(?:if|ifdef|ifndef|elif)\b", data)
               for data in sources.values()):
            uncertain = sorted({*uncertain, "conditional compilation"})
        code, dep = run(CLANG, "-MM", "-MT", "unit", *cmd, limit=128 * 1024)
        if code or not dep.startswith(b"unit:"):
            raise ValueError("CPP_INCLUDE_GRAPH_UNVERIFIED")
        dependencies = dep[5:].replace(b"\\\n", b"").decode().split()
        includes = sorted({
            name.removeprefix("/work/") for name in dependencies
            if name.removeprefix("/work/") in sources and name != source
        })
        code, diagnostics = run(
            TIDY, source, f'-config={{Checks: "-*,{QUALITY_RULE}"}}', "--", *unit.flags,
            limit=128 * 1024,
        )
        if code:
            raise ValueError("CPP_CLANG_TIDY_UNVERIFIED")
        warnings = [
            [path, int(line), int(column)]
            for path, line, column in DIAGNOSTIC.findall(diagnostics.decode())
            if path in sources
        ]
        files.append({
            "path": unit.path, "flags": unit.flags, "symbols": symbols, "calls": calls,
            "definitions": definitions,
            "includes": includes, "uncertainties": uncertain, "warnings": warnings,
        })
    return {**config, "files": files}, 0


def configure():
    profile = Path(__file__).with_name("CMakeLists.txt")
    if (WORK / profile.name).read_bytes() != profile.read_bytes():
        raise ValueError("CPP_CMAKE_PROFILE_UNVERIFIED")
    result, _ = run(
        CMAKE, "-S", str(WORK), "-B", str(BUILD), "-G", "Ninja",
        f"-DCMAKE_CXX_COMPILER={CLANG}", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
        "-DCMAKE_BUILD_TYPE=Debug", "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
    )
    return result == 0


def verify_generated_database(units, sources, config):
    expected = {unit.path: unit.flags for unit in units}
    generated = json.loads((BUILD / "compile_commands.json").read_bytes())
    checked = {}
    diagnostics = {}
    config["generated_compile_context"] = diagnostics
    for row in generated:
        path = Path(row["file"]).relative_to(WORK).as_posix()
        args = shlex.split(row["command"], posix=True)
        diagnostics[path] = {"compiler": args[0], "directory": row["directory"]}
        if (
            Path(args[0]).resolve() != Path(CLANG).resolve() or path in checked
            or Path(row["directory"]).resolve() != BUILD.resolve()
        ):
            raise ValueError("CPP_CMAKE_COMPILE_CONTEXT_CHANGED")
        flags = []
        skip = False
        for arg in args[1:]:
            if skip:
                skip = False
                continue
            if arg == "-o":
                skip = True
            elif arg in {"-c", "-fprofile-instr-generate", "-fcoverage-mapping", str(WORK / path)}:
                continue
            elif arg.startswith("-I"):
                include = Path(arg[2:]).relative_to(WORK).as_posix()
                flags.extend(("-I", include))
            else:
                flags.append(arg)
        diagnostics[path].update(actual_flags=flags, expected_flags=expected.get(path))
        if path not in sources or sorted(flags) != sorted(expected.get(path, ())):
            raise ValueError("CPP_CMAKE_COMPILE_CONTEXT_CHANGED")
        checked[path] = True
    if checked.keys() != expected.keys():
        raise ValueError("CPP_CMAKE_COMPILE_CONTEXT_CHANGED")


def test_project():
    env = {**os.environ, "LLVM_PROFILE_FILE": str(REPORT / "test-%p.profraw")}
    junit = REPORT / "tests.xml"
    status, _ = run(CTEST, "--test-dir", str(BUILD), "--output-junit", str(junit), env=env)
    if not junit.is_file() or junit.stat().st_size > 128 * 1024:
        raise ValueError("CPP_CTEST_REPORT_UNAVAILABLE")
    root = ET.fromstring(junit.read_bytes())
    cases = [
        [case.attrib["name"], "skip" if case.find("skipped") is not None
         else "fail" if case.find("failure") is not None else "pass"]
        for case in root.iter("testcase")
    ]
    profiles = sorted(REPORT.glob("test-*.profraw"))
    coverage = {}
    if profiles and len(profiles) <= 32:
        merged = str(REPORT / "coverage.profdata")
        code, _ = run(PROFDATA, "merge", "-sparse", "-o", merged, *(str(path) for path in profiles))
        if code == 0:
            code, raw = run(
                COV, "export", "-summary-only", f"-instr-profile={merged}",
                str(BUILD / "cpp_tests"),
            )
            if code == 0:
                report = json.loads(raw)
                for row in report["data"][0]["files"]:
                    path = row["filename"].removeprefix("/work/")
                    if path.startswith("src/"):
                        coverage[path] = row["summary"]["lines"]
    return {"cases": cases, "coverage": coverage, "ctest_exit": status}, status


def build_project(operation, config):
    sources = workspace_sources()
    units = compilation_units(
        {**sources, "compile_commands.json": (WORK / "compile_commands.json").read_bytes()},
        {path for path in sources if Path(path).suffix in CPP_SUFFIXES},
    )
    config["compile_flags"] = {unit.path: unit.flags for unit in units}
    if not configure():
        return {**config, "build": "UNVERIFIED", "reason": "CPP_CMAKE_CONFIGURE_UNVERIFIED"}, 1
    verify_generated_database(units, sources, config)
    status, _ = run(CMAKE, "--build", str(BUILD), "--parallel", "1")
    if status:
        return {**config, "build": "FAILED", "reason": "CPP_NATIVE_BUILD_FAILED"}, 1
    config["build"] = "PASSED"
    if operation == "build":
        return config, 0
    tests, status = test_project()
    return {**config, **tests}, status


def main(operation):
    REPORT.mkdir(mode=0o700)
    config = {"profile": PROFILE, "abi": ABI, "operation": operation}
    try:
        config["tools"] = toolchain()
        if operation == "analyze":
            report, status = analyze(config)
        else:
            report, status = build_project(operation, config)
    except CompilationUnavailable as error:
        report, status = {**config, "reason": str(error)}, 1
    except FileNotFoundError:
        report, status = {**config, "reason": "CPP_TOOL_OR_CONTEXT_UNAVAILABLE"}, 1
    except ValueError as error:
        reason = str(error)
        report, status = {
            **config, "reason": reason if re.fullmatch(r"CPP_[A-Z_]+", reason)
            else "CPP_TOOL_OUTPUT_UNVERIFIED",
        }, 1
    except (OSError, TypeError, KeyError, RecursionError, ET.ParseError):
        report, status = {**config, "reason": "CPP_TOOL_OUTPUT_UNVERIFIED"}, 1
    with (REPORT / "cpp.json").open("x") as stream:
        json.dump(report, stream, separators=(",", ":"))
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
