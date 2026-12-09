# F14-PY #32 · Python analysis and evidence

Python components are selected by the existing router, independently of Java
and the user's language hint. The analysis entry point verifies the canonical
manifest and V0 file hashes before reading the component. CPython AST reports
parse results. LibCST collects class and function definitions and resolves
single-file lexical function calls with one visible undecorated binding.
Attributes, runtime dispatch, imported and rebound targets remain unresolved.
CIR ranges use scalar columns and exclusive ends. A position whose source
bytes cannot be mapped remains unresolved.

Ruff 0.17.4 checks the verified Python bytes with a versioned fixed ruleset.
The invocation uses isolated configuration, the Python 3.13 target and no
cache or fixes. CIR quality findings preserve rule IDs and evidence links.
The adapter emits the measured finding count, tool configuration and scope.
Python findings are ineligible for patching under this delivery. Parse,
symbol, dependency, quality, test and coverage ability each requires its own
evidence.

## Isolated tests

`SandboxWorker.execute` accepts a routed Python component for the test
operation. It verifies the owner and execution consent, run scope, current
snapshot and the exact files in the sealed suite. The approved Linux Docker
image provides pytest 9.2.0 and coverage.py 7.18.0 from hash-pinned wheels.
The worker keeps the existing network, resource, UID and filesystem controls.

The sandbox runs the sealed tests with its own pytest configuration and
automatic plugins disabled. The receipt records actual case IDs and outcomes.
Coverage.py separately measures executable lines in the component's
non-test Python files. Reports are bounded, tied to the tool version and
environment, and validated against the sealed case IDs or declared coverage
paths before making a CIR claim. Missing, malformed or unmeasured reports
stay unavailable. Test and coverage output stays behind the sandbox evidence
boundary. This task establishes the Python adapter and worker entry point.
It does not implement Python candidate patching or mixed-language acceptance.

## Reproduction

Run static fixture and negative cases with the locked backend environment.

    uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/language_adapters/test_python_adapter.py tests/language_adapters/test_router.py tests/language_adapters/test_coordinates.py

On the existing approved Linux Docker host, build the sandbox image and
supply its immutable image ID as in the F06 acceptance workflow.

    docker build --tag genesis-sandbox:f06-tests infrastructure/sandbox
    export GENESIS_TEST_SANDBOX_IMAGE_ID="$(docker image inspect --format '{{.Id}}' genesis-sandbox:f06-tests)"
    uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/validation -v -ra

The real Python fixture checks two executed cases, four covered statements
and distinct pytest and coverage.py evidence. The same workflow runs the
existing Java E2E regression. See the [delivery report](../report.md) and
[task PR #117](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/117)
for local results and the final hosted verification.
