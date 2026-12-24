# F15-P0 #35 release assessment

**BLOCKED, acceptance pending.** Burkay Cakar (@cakarburkayy), rotation index 0.
Task branch feature/35-f15-p0. The last accepted product delivery is
[F14-MIX #34](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/137)
with [acceptance #138](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/138).
[Scope PR #143](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/143)
merged at 90e28db159ddafc290c82c38d80927e03a1ab36f. The main Java setup
step failed twice during an Adoptium API outage. The [run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51655947041)
has no passing pilot result for that revision.
[CI fix #144](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/144)
merged at c974512e16224f9895e217b24e9723e72eb2b2bf.
[Governance](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51660374298),
[Java](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51660374368)
and [backend](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51660374264)
passed on that main revision. F06 uses the same verified JDK. Its time
budget increased to 35 minutes to allow both native product cases.
See the [task matrix](docs/F15-P0.md) for the product flow, evidence boundary,
manual smoke command and remaining prerequisites.

## Implementation checkpoint

[53fd125](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/53fd1252dd27114c71113f4d73a5d050d53c4502)
connects the approval callback, unit grouping and three-attempt ledger,
bounded provider response, trusted profile reconstruction, candidate and
combined validation, and owner-only unit outcomes. A configuration error
or missing context cannot grant approval. Changes preserve the original
pilot files and frozen suite. Separate Python and Node compiler checks
run in the isolated image. Coverage records are bound to the actual subject.

## Local evidence

Incremental runs used the branch leading to the checkpoint above. The host
was Windows with WSL Ubuntu, Python 3.13.17 and Docker Desktop Linux
29.7.2. The seven-profile image ID was
sha256:f78144843d4b5ae74d49bad355126d62fde26497a410a2336e90111537f3a2c5.
All pytest commands used -c backend/pyproject.toml --rootdir . from the
checkout root unless otherwise noted. Counts overlap across focused runs.

| Command or test selection | Exit | Passed | Skipped |
|---|---:|---:|---:|
| python -m pytest backend/tests .github/scanners/test_smoke.py tests/language_adapters/test_f15_security.py | 0 | 47 | 0 |
| python -m pytest tests/language_adapters | 0 | 185 | 0 |
| python -m pytest tests/validation --ignore=tests/validation/test_f15_product.py | 0 | 100 | 0 |
| Product upload, two approvals, unit counts and archive checks with a synthetic proposal | 0 | 5 | 0 |
| C# and C++ identifier-only range refusal | 0 | 2 | 0 |
| python -B experiments/java-pilot/verify_integrity.py | 0 | 2 inventories | 0 |

The checkpoint's seven product cases passed in one Linux run (zero skips,
283.73 s). Five rejected a regression, then accepted a corrected proposal
from V0. Two stopped before model dispatch. Subsequent work retained the
Java local declaration during refactoring and added owner history counts.
The frontend passed 71 tests and its production build with Node 24.22.2
and npm 11.19.1. npm audit reported critical severity for Vite and high
severity for Monaco Editor and DOMPurify on the existing lock. Dependency
changes require separate review. Local governance passed 91 tests, the
documentation check, repository hygiene and the pinned pilot inventory.

## Native range and reporting follow-up

Roslyn preserves the identifier and supplies the full method span. Clang
binds the function definition to its declaration identity across translation
units. Both updated product cases rejected the regression and reached an
owner-only archive with the corrected proposal (2 passed, 0 skipped in
127.23 s). These replace the two blocked results above. Report rendering
checks the recorded counts against the approval and final archive. Fourteen
reporting tests passed, including malformed unit evidence rejection.
The full rebuild produced Docker image
sha256:74957602b42a3de30b1667f2d844bf5a1a73734531d608b3e46171db89356bcc.

The test-only Java digest and synthetic review metadata remain explicit
limitations. The separate sandbox suite covers broken
baselines, missing tests, individual regressions and combined regression.
The adapter suite includes timeout, signature and independent-unit checks.
The [live Qwen runs](tests/e2e/f15-p0/README.md) include two incomplete
scanner-backed reviews and one completed review with an unconfirmed label.

## Stored upload review

[7274d3e](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/7274d3ecbafaefa37422ce0e0870855a28d205df)
binds scanner evidence to the stored analysis. Seven scanner tests passed.
[Live Python receipts](tests/e2e/f15-p0/qwen-upload.json) include two
rejected worker responses with fabricated references. The default profile
completed with masking, three scanners and an unconfirmed INPUT_VALIDATION
label. The upload-to-ZIP smoke passed in 67.83 s with synthetic patch replies.

## Outstanding acceptance gates

The owner excluded live Groq generation from this run. It remains NOT_RUN. Four explicit opt-in smoke cases collect.
Real provider proposals, broader model reliability evidence, mixed final
delivery, file-level and multi-target jobs remain open. The existing web-only image needs the full worker
environment for this flow. [PR #142](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/142)
has an independent review request for @tahaugurtoyran. GitHub showed
zero submitted reviews at this checkpoint. Final hosted checks are pending. No task merge, acceptance, issue closure or rotation is claimed.
Resume #35 on this branch before preparing #36.
