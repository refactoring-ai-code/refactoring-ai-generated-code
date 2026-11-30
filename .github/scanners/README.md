# Backend CI scanner prerequisites

The `backend-checks` job installs Gitleaks 8.30.1, Semgrep 1.187.0, and OSV-Scanner
2.7.1 on Ubuntu x86-64. GitHub release assets and the pinned RustSec advisory
are checked before use. The Semgrep lock lists only the PyPI wheels selected for
Linux x86-64 with CPython 3.13. It includes hashes for every wheel. To refresh it,
resolve on that platform and Python version, verify the selected wheel URLs and
hashes against PyPI, and run the installation and smoke job with the new lock.

The smoke suite uses a synthetic Gitleaks marker, a local Semgrep rule with
metrics disabled, and a synthetic lockfile scanned against one pinned public
RustSec advisory. OSV is run offline with and without advisory data. This
single-advisory test database is only provided to the smoke suite; it cannot
establish that any project is clean. The workflow requires all four named smoke
tests to appear as successful in JUnit.

F07A's product tests can be collected under `tests/language_adapters/security/`
in the existing language adapter test step. The smoke results verify the
installed tools and do not supply UI, prompt, log, or report acceptance for F07A.
