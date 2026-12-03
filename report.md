# F09-CONTEXT delivery

[F09-CONTEXT #23](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/23)
is assigned to İsmail Çevik (@ismail-cevik), rotation index 3. The implementation
branch is `feature/23-f09-context`. The verified baseline is
`30a4ab1dd4869545217de77b3a6fa740ba1e4245` in GitHub repository 1391020028.

## Verified prerequisites and predecessor

- [F02-CONTRACT #11](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/52)
  and [F04-JAVA #14](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/67)
  are the accepted native prerequisites. Their recorded task PR and merge workflows passed.
- The [F08 delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/9f0048034103061ea24b6d731d432b1c436eb291/report.md)
  and [F08 technical report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/9f0048034103061ea24b6d731d432b1c436eb291/docs/F08-INTEGRATE.md)
  were read alongside [PR #88](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/88)
  and [acceptance #89](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/89).
  PR #88 lists implementation commit `fb340ab7b0fa1765bee11d7d730f8dd639220090`.
  The nine PR and eight main checks passed. All three F08 sandbox scenarios passed
  on both revisions. The backend rerun passed after the Maven Central incident.
  Review was requested and neither F08 PR had a submitted review at merge.
- The [#90 maintenance merge](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/90)
  is the verified implementation baseline. It retained the #23 assignment and scope.

## Criteria and implementation

| Criterion | Local evidence |
|---|---|
| Read/write scope tied to versioned baseline | The F08 adapter checks actor, run and approved frozen baseline; byte and full scope mismatches are rejected. The result includes source-bound read/write file identities, with protected targets rejected. |
| Budget overflow requests context or stops safely | The counter measures the actual masked reference bytes. Unknown counts or overflow are recorded in an incomplete package with intact references and unavailable payload. |
| Unknown external/dynamic contracts retained | The original CIR edge and its resolution reason stay in the trusted catalog. External target symbols and ambiguous relationships prevent completion. |
| Contract-based unit tests independent of UI completion | Tests under `tests/language_adapters/` verify the package contract without a browser or provider. They exercise both deterministic contract fixtures and the existing JavaParser helper. |

The [technical report](docs/F09-CONTEXT.md) documents the reusable symbol,
dependency and budget components in `backend/refactoring/context/`. F04's
call-only evidence leaves effects unknown for the current Java entry point.
The builder stops safely when it cannot substantiate complete effects.

## Verification and publication

Local commands ran against the F09 working tree based on the SHA above, on
Windows with CPython 3.13.17, uv 0.13.7, Ruff 0.17.4, Temurin 21.0.11, Node 24.13.0,
Maven 3.9.11 and the checksum-verified PMD/CPD 7.29.0 distribution. The Java helper
was built from the pinned source in the temporary test environment.

| Check | Result |
|---|---|
| `python -m pytest -p no:cacheprovider -c backend/pyproject.toml --rootdir . tests/language_adapters/test_f09_context.py tests/language_adapters/test_f09_gate1.py -q --tb=short` | PASS (exit 0), 17 passed, 0 skipped. The real Java helper and persisted SQLite Gate 1 path ran. Gate 1 uses a synthetic seal-shaped sandbox receipt for this contract test. |
| `ruff check backend/app backend/tests` and `ruff check --config backend/pyproject.toml backend/language_adapters backend/analyzers backend/refactoring/context tests/language_adapters` | PASS (exit 0 for each). |
| `python -m pytest -p no:cacheprovider -c backend/pyproject.toml --rootdir . backend/tests -q --tb=short` | FAIL (exit 1), 40 passed, 1 failed, 0 skipped. The pre-existing Windows ZIP writer behavior converts the backslash before the unsafe-path test reaches the API. The [F08 delivery report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/9f0048034103061ea24b6d731d432b1c436eb291/report.md) records the same platform issue. |
| `python -m pytest -p no:cacheprovider -c backend/pyproject.toml --rootdir . tests/language_adapters -q --tb=short` | FAIL (exit 1), 57 passed, 3 failed, 2 setup errors, 0 skipped. All 11 PMD/CPD cases passed. The F07A scan cases require the pinned Linux scanner environment, advisory DB and no-follow source reads. |
| `python -B -m unittest discover -s tests/governance -v` | FAIL (exit 1), 85 run, 2 errors, 0 skipped. Both errors are Windows symlink privilege error 1314. |
| `python -B scripts/governance/check_docs.py` and `python -B scripts/governance/security_check.py` | PASS (exit 0 for each). |
| `python -B experiments/java-pilot/verify_integrity.py` | PASS (exit 0), 5 V0 files and 1 frozen test. The F08 frozen-suite manifest matches the accepted SHA-256 `525ec7bf9deb64e9e867df6d845ca2d39d68fffb71282c37670f2d30e7343e4d`. |
| `git diff --check HEAD` with a temporary index including new paths | PASS (exit 0), all 13 changed files in task or common delivery scope. |

The same Windows commands ran against a clean archive of the pinned baseline.
The comparison matched all unsuccessful test cases by name and outcome in the
two pytest suites, along with both named governance errors. The baseline had
40 passing adapter tests. The F09 working tree had 57, adding 17 passing cases
while reproducing the same eight pre-existing failures or errors across all suites.

Windows Application Control blocked execution of both utilities needed to start
the local Ubuntu test machine. The required Ubuntu run is tracked on [task PR #91](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/91).
`LOCAL_VERIFIED` is blocked on the broader checks in the supported environment.
`HOSTED_VERIFIED` is pending the task PR checks.
`HANDOFF_ACCEPTED` is pending the separate acceptance process. Taha Uğur Toyran
(@tahaugurtoyran) is the conditional next developer after acceptance.
