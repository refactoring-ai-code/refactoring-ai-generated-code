"""Put the real F07A tool test names and outcomes in the hosted terminal log."""

PRODUCT_CASES = {
    "test_gitleaks_real_report_is_redacted_before_storage",
    "test_semgrep_real_report_resolves_unicode_crlf",
    "test_osv_scanner_real_offline_advisory_and_unavailable_data",
}


def pytest_terminal_summary(terminalreporter):
    found = {}
    for result in ("passed", "failed", "error", "skipped"):
        for report in terminalreporter.stats.get(result, []):
            name = report.nodeid.rsplit("::", 1)[-1]
            if name in PRODUCT_CASES:
                found[name] = result
    if not found:
        return
    terminalreporter.write_sep("-", "F07A real scanner results")
    for name in sorted(PRODUCT_CASES):
        terminalreporter.write_line(f"{name}: {found.get(name, 'not run')}")
    terminalreporter.write_line(
        f"Passed: {list(found.values()).count('passed')}; "
        f"skipped: {list(found.values()).count('skipped')}.",
    )
