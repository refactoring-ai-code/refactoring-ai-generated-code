"""Negative and boundary cases for untrusted Surefire and JaCoCo evidence."""

import pytest

from backend.validation.sandbox.docker import RuntimeResult
from backend.validation.sandbox.reports import JavaReports, decode_java_reports
from backend.validation.test_adapters.java_reports import (
    InvalidReport,
    jacoco_line,
    observed_tests,
    sure_fire,
)


def junit(body="", *, tests=0, failures=0, skipped=0, errors=0):
    return (
        f'<testsuite tests="{tests}" failures="{failures}" skipped="{skipped}" errors="{errors}">'
        f'{body}</testsuite>'
    ).encode()


def runtime(*reports, code=0):
    return RuntimeResult(
        "COMPLETED" if not code else "FAILED",
        "COMMAND_EXITED_ZERO" if not code else "TEST_COMMAND_NONZERO",
        environment_sha256="a" * 64, container_exit_code=code,
        java_reports=JavaReports(reports, None), report_status="COLLECTED",
    )


def test_absent_zero_and_malformed_reports_cannot_pass():
    assert observed_tests(runtime(), "test", None).reason == "NO_TRUSTWORTHY_TEST_REPORT"
    assert observed_tests(runtime(junit()), "test", None).reason == "ZERO_TEST_CASES"
    assert observed_tests(runtime(b"<testsuite>"), "test", None).reason == "INVALID_JUNIT_REPORT"
    inconsistent = junit('<testcase name="a" classname="C"/>')
    assert observed_tests(runtime(inconsistent), "test", None).reason == "INVALID_JUNIT_REPORT"


def test_stable_identity_skips_failures_and_inventory_mismatch():
    passed = junit('<testcase classname="C" name="a"/>', tests=1)
    skipped = junit('<testcase name="a" classname="C"><skipped/></testcase>', tests=1, skipped=1)
    failed = junit('<testcase name="a" classname="C"><failure/></testcase>', tests=1, failures=1)
    case, = sure_fire((passed,))
    assert sure_fire((skipped,))[0].id == case.id == sure_fire((failed,))[0].id
    assert observed_tests(runtime(skipped), "test", [case.id]).reason == "TESTS_SKIPPED"
    assert observed_tests(runtime(failed), "test", [case.id]).reason == "INCONSISTENT_TEST_EXIT"
    assert observed_tests(runtime(failed, code=20), "test", [case.id]).outcome == "FAILED"
    assert observed_tests(runtime(passed), "test", []).reason == "SUITE_INVENTORY_MISMATCH"
    with pytest.raises(InvalidReport, match="Duplicate"):
        sure_fire((passed, passed))


def test_xml_external_entities_and_transport_traversal_are_rejected():
    with pytest.raises(InvalidReport, match="Unsupported XML"):
        sure_fire((b'<!DOCTYPE testsuite SYSTEM "file:///outside">' + junit(),))
    with pytest.raises(InvalidReport):
        sure_fire((b" " * (256 * 1024 + 1),))
    with pytest.raises(ValueError):
        decode_java_reports(b'{"junit":{"../TEST-x.xml":"YQ=="},"jacoco":null}')
    with pytest.raises(ValueError):
        decode_java_reports(b" " * (704 * 1024 + 1))


def test_jacoco_line_denominator_and_zero_lines_are_explicit():
    prefix = (b'<?xml version="1.0" encoding="UTF-8"?>'
              b'<!DOCTYPE report PUBLIC "-//JACOCO//DTD Report 1.1//EN" "report.dtd">'
              b'<report><package name="org/genesis/pilot"><sourcefile name="Inventory.java">')
    suffix = b'</sourcefile></package></report>'
    lines = b'<line nr="1" ci="2" mi="0"/><line nr="2" ci="0" mi="1"/>'
    counter = b'<counter type="LINE" covered="1" missed="1"/>'
    coverage = jacoco_line(prefix + lines + counter + suffix)
    assert (coverage.covered, coverage.missed, coverage.denominator) == (1, 1, 2)
    assert coverage.percent == 50
    assert coverage.target_met is False
    assert jacoco_line(prefix + suffix).reason == "ZERO_LINES"
    assert jacoco_line(prefix + suffix).percent is None
    with pytest.raises(InvalidReport):
        jacoco_line(prefix + lines + b'<counter type="LINE" covered="2" missed="0"/>' + suffix)
