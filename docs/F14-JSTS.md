# F14-JSTS #33 · JavaScript and TypeScript adapters

The router identifies JavaScript and TypeScript independently and dispatches
each manifest-owned component after the normal V0 digest checks. The shared
Node helper supplies TypeScript Compiler API observations from source strings.
It reads neither uploaded tooling configurations nor runtime dependencies.
It records syntax failures, definitions, and static module edges. Dynamic
imports, CommonJS binding ambiguity, external packages, and references outside
the component remain unresolved. Positions are converted from UTF-16 to CIR
Unicode-scalar columns and validated against the verified source bytes.

ESLint 10.17.0 and Typescript ESLint Parser 8.75.0 use a fixed local ruleset,
with tool versions verified against the repository's toolchain lock. The
adapter reports a whole-component quality count only when every selected file
produced a usable result. Findings remain ineligible for automatic patching.
Static analysis, actual test execution, type checking, and coverage have
separate capabilities and evidence.

## Isolated execution

The existing SandboxWorker checks ownership, execution consent, snapshot
identity, the routed component, and the frozen test IDs. The JS/TS plan
selects a package root with a matching npm lockfile v3. The admitted profile
supports self-contained packages without third-party workspace dependencies.
Only that component's selected source and test files and its package/lock
are sent. External package installation, inherited workspace locks, and
uploaded Vitest, Vite, ESLint, or TypeScript configuration are outside the
implemented profile. The runner's resource, UID, network, and filesystem
controls stay in force, and it rechecks every admitted input hash.

The optional `jsts` sandbox image target adds pinned Node.js 24.22.2,
TypeScript 6.0.3, Vitest 5.1.0, and its matching V8 provider alongside the
existing Java and Python workload. The guest emits bounded data with hashed
test IDs, versioned statuses, and line counts. The host verifier reconciles
the sealed case IDs and the guest exit result. Passing, failing, and skipped
cases remain distinct. Coverage requires complete line measurements for the
selected component; missing or partial reports do not imply zero. The
TypeScript subprocess also records a scoped no-emit typecheck. A TypeScript
fixture execution does not establish a whole-repository build or compatibility
with user-controlled tsc settings.

## Reproduce

```text
npm ci --prefix backend/language_adapters/javascript/toolchain --ignore-scripts
uv sync --project backend --locked
uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/language_adapters/test_jsts_adapter.py tests/language_adapters/test_router.py
```

The F06 workflow builds the pinned JS/TS image and exercises the real
Vitest/V8 tests, including both language fixtures and failed/skipped cases.

```bash
docker build --target jsts --tag genesis-sandbox:f06-tests \
  --build-context jsts-toolchain=backend/language_adapters/javascript/toolchain \
  infrastructure/sandbox
export GENESIS_TEST_SANDBOX_IMAGE_ID="$(docker image inspect --format '{{.Id}}' genesis-sandbox:f06-tests)"
uv run --project backend --locked python -m pytest -c backend/pyproject.toml --rootdir . tests/validation
```

Use the existing approved Linux worker for the full SandboxWorker verification.
Local Docker guest and regression evidence is in the [delivery report](../report.md).
See [task PR #120 checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/120/checks)
for hosted verification.
