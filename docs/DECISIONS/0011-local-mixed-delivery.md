# ADR 0011 — Local P0 and mixed delivery

This extends [ADR 0010](0010-mixed-snapshot-verification.md) under #156.
Local generation uses a test adapter to an operator-controlled loopback
Qwen3-Coder endpoint. Production provider settings are unchanged. The adapter
sends only the selected unit and relevant rules for Python and statement edits.
The normal candidate validator owns range, signature and behavior checks.
Test actors supply approval requests. The cloud matrix remains mandatory
before release under #155.

## Eight-root profile

A trusted operator installs MixedDelivery on app.state and calls prepare for
an authenticated snapshot. The default API exposes no runner. The opt-in
[reference profile](../../tests/validation/f15_eight_roots.py) registers a
known fixture, fixed sandbox suites and a reviewed React change. Never
initialize the reference profile from a client upload. Only exact matches
are accepted. The seven independent generation runs provide separate evidence.
The mixed archive contains the reviewed UI correction and unchanged peers.

The worker verifies the baseline, candidate, service contracts, toolchain and
offline scans before presenting the issue. POST select records the selection
and exposes the replacement for review. POST approve binds the subject hash
and repeats validation. The owner can retrieve the same stored ZIP, JSON,
HTML and PDF through /api/mixed and see the run in history. Requests include
the inventory digest and idempotency key. A stale lock, invalid gate order,
different replay or changed archive blocks delivery.

Gitleaks and Semgrep inspect the original trees. For dependency-free scripts
OSV uses pinned sandbox dependencies plus the frontend React lock. These
inputs stay outside the ZIP. The report distinguishes existing observations
from regressions. An incomplete scanner or new observation blocks delivery.
Review outstanding advisories before release. This profile makes no claim
about arbitrary mixed repositories or production cloud readiness.
