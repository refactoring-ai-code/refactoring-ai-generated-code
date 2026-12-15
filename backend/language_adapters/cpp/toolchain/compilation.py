"""Portable compilation database admitted by the Clang worker."""

import json
import re
import shlex
from dataclasses import dataclass
from pathlib import PurePosixPath

CPP_SUFFIXES = frozenset({".cc", ".cpp", ".cxx", ".c++"})
HEADER_SUFFIXES = frozenset({".h", ".hh", ".hpp", ".hxx", ".h++"})
DATABASE = "compile_commands.json"
PROFILE = "genesis-clang19-cmake-linux-amd64-v1"
CLANG_VERSION = "19.1.7"
CMAKE_VERSION = "3.31.6"
QUALITY_RULE = "readability-simplify-boolean-expr"
ABI = "x86_64-pc-linux-gnu"

_PATH_PART = re.compile(r"[A-Za-z0-9_+.-]+")
_DEFINITION = re.compile(r"-(?:D|U)[A-Za-z_][A-Za-z_0-9]*(?:=[A-Za-z_0-9.+-]+)?")
_FLAGS = frozenset({
    "-std=c++17", "-std=c++20", "-std=c++23", "-O0", "-O1", "-O2", "-O3", "-g",
    "-Wall", "-Wextra", "-Wpedantic", "-pedantic", "-Werror", "-fPIC",
})


class CompilationUnavailable(ValueError):
    """The recorded compilation context is missing or outside the supported profile."""


@dataclass(frozen=True)
class TranslationUnit:
    path: str
    flags: tuple[str, ...]


def relative_path(value: str, *, allow_dot: bool = False) -> str:
    if allow_dot and value == ".":
        return ""
    if not isinstance(value, str) or not value or len(value) > 240 or any(
        part in {"", ".", ".."} or not _PATH_PART.fullmatch(part)
        for part in value.split("/")
    ):
        raise CompilationUnavailable("CPP_UNSAFE_COMPILE_DATABASE_PATH")
    return value


def inside(directory: str, value: str) -> str:
    return f"{directory}/{value}" if directory and value else directory or value


def _arguments(row: dict) -> list[str]:
    if ("arguments" in row) == ("command" in row):
        raise CompilationUnavailable("CPP_COMPILE_DATABASE_UNVERIFIED")
    command = row.get("command")
    values = row.get("arguments") if command is None else shlex.split(command, posix=True)
    if (
        not isinstance(values, list) or not 2 <= len(values) <= 64
        or any(not isinstance(value, str) or not value or len(value) > 256 for value in values)
        or values[0] not in {"clang++", "clang++-19"}
    ):
        raise CompilationUnavailable("CPP_UNSAFE_COMPILE_DATABASE_ARGUMENT")
    return values[1:]


def _flags(row: dict, directory: str, path: str, paths: set[str]) -> tuple[str, ...]:
    args = iter(_arguments(row))
    flags = []
    input_seen = False
    for argument in args:
        if argument == "-I" or argument.startswith("-I"):
            value = next(args, "") if argument == "-I" else argument[2:]
            include = inside(directory, relative_path(value, allow_dot=True))
            if not any(item.startswith(f"{include}/") for item in paths) and include:
                raise CompilationUnavailable("CPP_INCLUDE_DIRECTORY_UNAVAILABLE")
            flags.extend(("-I", include or "."))
        elif argument == "-o":
            relative_path(next(args, ""))
        elif argument == "-c":
            continue
        elif argument in _FLAGS or _DEFINITION.fullmatch(argument):
            flags.append(argument)
        elif not argument.startswith("-") and inside(directory, relative_path(argument)) == path:
            if input_seen:
                raise CompilationUnavailable("CPP_COMPILE_DATABASE_UNVERIFIED")
            input_seen = True
        else:
            raise CompilationUnavailable("CPP_UNSAFE_COMPILE_DATABASE_ARGUMENT")
    if not input_seen or sum(flag.startswith("-std=") for flag in flags) != 1:
        raise CompilationUnavailable("CPP_COMPILE_DATABASE_UNVERIFIED")
    return tuple(flags)


def compilation_units(files: dict[str, bytes], paths: set[str]) -> tuple[TranslationUnit, ...]:
    if DATABASE not in files:
        raise CompilationUnavailable("CPP_COMPILE_DATABASE_MISSING")
    raw = files[DATABASE]
    if len(raw) > 128 * 1024:
        raise CompilationUnavailable("CPP_COMPILE_DATABASE_LIMIT")
    units = {}
    try:
        rows = json.loads(raw)
        if not isinstance(rows, list) or not 0 < len(rows) <= 128:
            raise CompilationUnavailable("CPP_COMPILE_DATABASE_UNVERIFIED")
        for row in rows:
            if not isinstance(row, dict) or set(row) - {
                "directory", "file", "command", "arguments", "output",
            }:
                raise CompilationUnavailable("CPP_COMPILE_DATABASE_UNVERIFIED")
            directory = relative_path(row["directory"], allow_dot=True)
            path = inside(directory, relative_path(row["file"]))
            if row.get("output") is not None:
                relative_path(row["output"])
            if path not in paths or path in units or PurePosixPath(path).suffix not in CPP_SUFFIXES:
                raise CompilationUnavailable("CPP_TRANSLATION_UNIT_UNVERIFIED")
            units[path] = TranslationUnit(path, _flags(row, directory, path, set(files)))
    except CompilationUnavailable:
        raise
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        raise CompilationUnavailable("CPP_COMPILE_DATABASE_UNVERIFIED") from error
    if units.keys() != paths:
        raise CompilationUnavailable("CPP_TRANSLATION_UNIT_MISSING")
    return tuple(units[path] for path in sorted(units))
