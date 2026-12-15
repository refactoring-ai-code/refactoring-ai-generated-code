import json

import pytest

from backend.language_adapters.cpp.toolchain.compilation import (
    CompilationUnavailable,
    TranslationUnit,
    compilation_units,
)


def database(arguments, *, source="src/math.cpp", directory="."):
    return {
        "compile_commands.json": json.dumps([{
            "directory": directory, "file": source, "arguments": arguments,
        }]).encode(),
        "src/math.cpp": b"#include <math.hpp>\n",
        "include/math.hpp": b"int twice(int x);\n",
    }


def test_portable_database_retains_verified_flags():
    files = database(["clang++-19", "-Iinclude", "-DGENESIS=1", "-std=c++20",
                      "-o", "out/math.o", "-c", "src/math.cpp"])
    assert compilation_units(files, {"src/math.cpp"}) == (
        TranslationUnit("src/math.cpp", ("-I", "include", "-DGENESIS=1", "-std=c++20")),
    )


@pytest.mark.parametrize("unsafe", [
    "-fplugin=evil.so", "-I/etc", "-I../outside", "@args.rsp", "../src/math.cpp",
    "-Xclang", "/usr/bin/clang++-19", "-include=config.hpp", "-resource-dir=other",
])
def test_compile_database_rejects_unsafe_arguments(unsafe):
    files = database(["clang++-19", "-std=c++20", unsafe, "src/math.cpp"])
    with pytest.raises(CompilationUnavailable, match="CPP_UNSAFE_COMPILE_DATABASE"):
        compilation_units(files, {"src/math.cpp"})


def test_missing_database_is_unavailable():
    with pytest.raises(CompilationUnavailable, match="CPP_COMPILE_DATABASE_MISSING"):
        compilation_units({}, {"src/math.cpp"})
