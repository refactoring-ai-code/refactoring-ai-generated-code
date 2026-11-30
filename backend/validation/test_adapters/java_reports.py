"""Bounded Surefire and JaCoCo interpretation for the Java inventory pilot."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from backend.core.schemas.validation import canonical_sha256
from backend.validation.sandbox.docker import RuntimeResult

from .java_pilot import SOURCE

_MAX_XML_BYTES = 256 * 1024
_MAX_TOTAL_XML_BYTES = 512 * 1024
_MAX_CASES = 2048
_JACOCO_DOCTYPE = '<!DOCTYPE report PUBLIC "-//JACOCO//DTD Report 1.1//EN" "report.dtd">'
_DECIMAL = re.compile(r"[0-9]{1,9}")
_DECLARATION = re.compile(r"^(<\?xml[^?]*\?>\s*)?")


class InvalidReport(ValueError):
    """A report could not substantiate execution or measurement."""


@dataclass(frozen=True)
class Case:
    id: str
    outcome: Literal["PASSED", "FAILURE", "ERROR", "SKIPPED"]


@dataclass(frozen=True)
class TestObservation:
    outcome: Literal["PASSED", "FAILED", "UNVERIFIED"]
    reason: str | None
    cases: tuple[Case, ...] = ()

    @property
    def counts(self) -> dict[str, int]:
        counts = Counter(case.outcome for case in self.cases)
        return {
            "total": len(self.cases), "passed": counts["PASSED"],
            "failed": counts["FAILURE"] + counts["ERROR"], "skipped": counts["SKIPPED"],
        }


@dataclass(frozen=True)
class Coverage:
    files: tuple[str, ...] = (SOURCE,)
    covered: int | None = None
    missed: int | None = None
    reason: str | None = None

    @property
    def denominator(self) -> int | None:
        if self.covered is None or self.missed is None:
            return None
        return self.covered + self.missed

    @property
    def percent(self) -> float | None:
        if not self.denominator or self.covered is None:
            return None
        return 100 * self.covered / self.denominator

    @property
    def target_met(self) -> bool | None:
        if not self.denominator or self.covered is None:
            return None
        return 5 * self.covered >= 4 * self.denominator


def _root(xml: bytes, *, jacoco: bool = False) -> ET.Element:
    if not 0 < len(xml) <= _MAX_XML_BYTES:
        raise InvalidReport("Invalid XML size.")
    try:
        content = xml.decode("utf-8-sig")
        if jacoco:
            start = _DECLARATION.match(content).end()
            if content.startswith(_JACOCO_DOCTYPE, start):
                content = content[:start] + content[start + len(_JACOCO_DOCTYPE):]
        if "<!" in content.replace("<!--", "").replace("<![CDATA[", ""):
            raise InvalidReport("Unsupported XML declaration.")
        return ET.fromstring(content)
    except (UnicodeError, ET.ParseError):
        raise InvalidReport("Malformed XML.") from None


def _number(element: ET.Element, key: str) -> int:
    text = element.get(key, "")
    if not _DECIMAL.fullmatch(text):
        raise InvalidReport("Missing or invalid count.")
    return int(text)


def sure_fire(reports: tuple[bytes, ...]) -> tuple[Case, ...]:
    if len(reports) > 32 or sum(map(len, reports)) > _MAX_TOTAL_XML_BYTES:
        raise InvalidReport("Too many Surefire reports.")
    cases = {}
    for xml in reports:
        suite = _root(xml)
        if suite.tag != "testsuite" or any(child.tag not in {
            "testcase", "properties", "system-out", "system-err",
        } for child in suite):
            raise InvalidReport("Unexpected Surefire root.")
        counts = Counter()
        for case in suite.findall("testcase"):
            name, classname = case.get("name", ""), case.get("classname", "")
            if not all(0 < len(value) <= 512 and value.strip() for value in (classname, name)):
                raise InvalidReport("Missing test identity.")
            case_id = "case:" + canonical_sha256([classname, name])
            if case_id in cases or len(cases) == _MAX_CASES:
                raise InvalidReport("Duplicate or excessive cases.")
            statuses = [child.tag for child in case if child.tag not in {
                "system-out", "system-err",
            }]
            if len(statuses) > 1 or any(s not in {"failure", "error", "skipped"} for s in statuses):
                raise InvalidReport("Ambiguous case outcome.")
            outcome = statuses[0].upper() if statuses else "PASSED"
            counts[outcome] += 1
            cases[case_id] = Case(case_id, outcome)
        if (
            _number(suite, "tests") != counts.total()
            or _number(suite, "failures") != counts["FAILURE"]
            or _number(suite, "errors") != counts["ERROR"]
            or _number(suite, "skipped") != counts["SKIPPED"]
        ):
            raise InvalidReport("Surefire summary differs from observed cases.")
    return tuple(cases[key] for key in sorted(cases))


def jacoco_line(xml: bytes) -> Coverage:
    report = _root(xml, jacoco=True)
    if report.tag != "report":
        raise InvalidReport("Unexpected JaCoCo root.")
    sources = [
        source
        for package in report.findall("package") if package.get("name") == "org/genesis/pilot"
        for source in package.findall("sourcefile") if source.get("name") == "Inventory.java"
    ]
    if len(sources) != 1:
        raise InvalidReport("Coverage source is missing or repeated.")
    source = sources[0]
    counters = [entry for entry in source.findall("counter") if entry.get("type") == "LINE"]
    if len(counters) > 1:
        raise InvalidReport("Repeated line counter.")
    observed = set()
    covered = missed = 0
    for line in source.findall("line"):
        number = _number(line, "nr")
        if number == 0 or number in observed:
            raise InvalidReport("Invalid or repeated line.")
        observed.add(number)
        ci, mi = _number(line, "ci"), _number(line, "mi")
        covered += ci > 0
        missed += ci == 0 and mi > 0
    if counters and (_number(counters[0], "covered"), _number(counters[0], "missed")) != (
        covered, missed,
    ):
        raise InvalidReport("JaCoCo line counter disagrees with the source lines.")
    if not counters and covered + missed:
        raise InvalidReport("Missing line counter.")
    return Coverage(
        covered=covered, missed=missed, reason=None if covered + missed else "ZERO_LINES",
    )


def observed_tests(
    runtime: RuntimeResult, operation: str, expected: list[str] | None,
) -> TestObservation:
    if operation == "build":
        return TestObservation("UNVERIFIED", "BUILD_ONLY")
    if runtime.reason not in {
        "COMMAND_EXITED_ZERO", "TEST_COMMAND_NONZERO", "COMMAND_EXITED_NONZERO",
    }:
        return TestObservation("UNVERIFIED", runtime.reason)
    if runtime.environment_sha256 is None or runtime.status not in {"COMPLETED", "FAILED"}:
        return TestObservation("UNVERIFIED", "ENVIRONMENT_UNVERIFIED")
    if runtime.report_status == "INVALID":
        return TestObservation("UNVERIFIED", "INVALID_REPORT_TRANSPORT")
    if not runtime.java_reports or not runtime.java_reports.junit:
        return TestObservation("UNVERIFIED", "NO_TRUSTWORTHY_TEST_REPORT")
    try:
        cases = sure_fire(runtime.java_reports.junit)
    except InvalidReport:
        return TestObservation("UNVERIFIED", "INVALID_JUNIT_REPORT")
    if not cases:
        return TestObservation("UNVERIFIED", "ZERO_TEST_CASES")
    if expected is not None and set(expected) != {case.id for case in cases}:
        return TestObservation("UNVERIFIED", "SUITE_INVENTORY_MISMATCH")
    failed = any(case.outcome in {"FAILURE", "ERROR"} for case in cases)
    if failed and runtime.container_exit_code == 20:
        return TestObservation("FAILED", "BASELINE_TEST_FAILURE", cases)
    if failed or runtime.container_exit_code != 0:
        return TestObservation("UNVERIFIED", "INCONSISTENT_TEST_EXIT")
    if any(case.outcome == "SKIPPED" for case in cases):
        return TestObservation("UNVERIFIED", "TESTS_SKIPPED", cases)
    return TestObservation("PASSED", None, cases)


def observed_coverage(runtime: RuntimeResult, operation: str) -> Coverage:
    if operation == "build":
        return Coverage(reason="BUILD_ONLY")
    if not runtime.java_reports or runtime.java_reports.jacoco is None:
        return Coverage(reason="JACOCO_REPORT_UNAVAILABLE")
    try:
        return jacoco_line(runtime.java_reports.jacoco)
    except InvalidReport:
        return Coverage(reason="INVALID_JACOCO_REPORT")
