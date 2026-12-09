"""Bound sandbox report envelopes before handing bytes to language adapters."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass

_MAX_XML_BYTES = 256 * 1024
_MAX_TOTAL_XML_BYTES = 512 * 1024
_MAX_WIRE_BYTES = 704 * 1024
_REPORT_NAME = re.compile(r"TEST-[A-Za-z0-9_.-]{1,160}\.xml")


@dataclass(frozen=True)
class JavaReports:
    junit: tuple[bytes, ...]
    jacoco: bytes | None


def decode_java_reports(data: bytes) -> JavaReports:
    if not 0 < len(data) <= _MAX_WIRE_BYTES:
        raise ValueError("Invalid report envelope size.")
    try:
        envelope = json.loads(data)
        if not isinstance(envelope, dict) or set(envelope) != {"junit", "jacoco"}:
            raise ValueError
        junit = envelope["junit"]
        if not isinstance(junit, dict) or len(junit) > 32:
            raise ValueError
        if any(not _REPORT_NAME.fullmatch(name) for name in junit):
            raise ValueError

        def xml(encoded: str) -> bytes:
            if not isinstance(encoded, str):
                raise ValueError
            value = base64.b64decode(encoded, validate=True)
            if not 0 < len(value) <= _MAX_XML_BYTES:
                raise ValueError
            return value

        tests = tuple(xml(encoded) for _, encoded in sorted(junit.items()))
        jacoco = xml(envelope["jacoco"]) if envelope["jacoco"] is not None else None
        if sum(map(len, tests)) + len(jacoco or b"") > _MAX_TOTAL_XML_BYTES:
            raise ValueError
        return JavaReports(tests, jacoco)
    except (ValueError, RecursionError):
        raise ValueError("Invalid Java report envelope.") from None


@dataclass(frozen=True)
class PythonReports:
    pytest: bytes
    coverage: bytes | None


def decode_python_reports(data: bytes) -> PythonReports:
    if not 0 < len(data) <= _MAX_WIRE_BYTES:
        raise ValueError("Invalid report envelope size.")
    try:
        envelope = json.loads(data)
        if not isinstance(envelope, dict) or set(envelope) != {"pytest", "coverage"}:
            raise ValueError

        def report(encoded: str) -> bytes:
            if not isinstance(encoded, str):
                raise ValueError
            value = base64.b64decode(encoded, validate=True)
            if not 0 < len(value) <= _MAX_XML_BYTES:
                raise ValueError
            return value

        tests = report(envelope["pytest"])
        coverage = report(envelope["coverage"]) if envelope["coverage"] is not None else None
        return PythonReports(tests, coverage)
    except (ValueError, RecursionError):
        raise ValueError("Invalid Python report envelope.") from None
