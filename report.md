# F15-P0 #35 release assessment

**BLOCKED, acceptance pending.** Burkay Cakar (@cakarburkayy), rotation index 0.
Initial branch feature/35-f15-p0. Correction branch fix/35-f15-patch-jobs. The last accepted product delivery is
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

## Integration and follow-up on 2026-12-25

[Task PR #142](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/142)
merged bc6dd348c22f3f611b5c683a5522dfbc7bfb301c as b8a7e3879760b50d7b979ae7c3837ce54efee713.
Independent review was requested. No review was submitted at merge.
[PR](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51661303965)
and [main](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51664057147)
each ran 108 sandbox cases including seven product scenarios, zero skipped.
The [original dependency audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51661304061)
passed. An [edit-triggered audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51664049459)
observed a moved main after merge. The [merged revision audit](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51664496684)
verified the exact base, head and merge. The local C# security comparison
was incomplete in one run. The C# and Go modules passed all 14 tests on
repeat and the complete suite passed 108 tests in 839.84 s. The cause of
the intermittent scanner failure remains unknown.

[PR #145](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/145)
merged at 19e60a14c5e57009c23423dcb76b8c6482298b25, the correction baseline.
[ADR 0009](docs/DECISIONS/0009-patch-job-provenance.md) preserves CIR 1.0.
The worker persists a separate proposal receipt for new callable jobs.
The new proposal builder checks exact Ruff edits, bounded file expressions
and atomic multi-target replies. History rejects invalid selections and
inconsistent outcome counts. See [reproduction and limits](docs/F15-P0.md).

Local contract verification ran 55 checks, zero skips. Schema regeneration
left the legacy exports unchanged. Linux adapter tests passed 190 cases
before the payment response regression test was added. All three Ollama
boundary tests then passed without contacting a model.

## Outstanding acceptance gates

Groq was excluded by the owner. The authorized zero-extra-cost Ollama trial
sent one synthetic Python callable to glm-5.3-flash:cloud via the local
daemon. HTTP 402 ended the trial with TRANSPORT_UNAVAILABLE, pytest exit 1.
No provider patch, accepted candidate or final ZIP resulted from this call.
The worker now disables further dispatch on that provider instance after 402.
A separate operator trial of DeepSeek V4.1 Flash also returned HTTP 402 on its first request. No prompts, credentials or response bodies are stored
in this report.

[Correction PR #146](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/146)
adds a versioned tool bundle, real Ruff F401 replay at candidate validation
and atomic multi-method dispatch. The no-key Python case passed both gates,
ZIP and report assertions in 20.68 s. The stored receipt contained no model
and zero tokens. Run the sandbox command in docs/F15-P0.md with
tests/validation/test_f15_tool.py for that case. Running pytest on
tests/language_adapters/test_f15*.py passed all 29 cases in 3.48 s.
The local frontend check passed 72 tests and the build. An earlier full
local run encountered C# and JavaScript product failures. The focused C#
case passed on repeat. Use the latest CI revision for delivery evidence.

## F15-P0-B technical handoff

Cafer Tayyar Kılınç continues the [#147 subtask](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/147)
on #146. The registered #35 owner and index remain unchanged. Native blockers
#30, #31, #20 and #34 are closed with matching acceptance records.
At head 0190daf4a453666f28e1ab9fade9d6caf1be223e the [F06 job](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51701600125/job/159824194579)
passed 109/109 with zero skips, including seven product cases. It passed the
three cases that failed in the previous local 106/109 run (Java ZIP security,
missing C# skipped count and incomplete C# candidate security). The earlier
106/108 C# and JavaScript incident was separate. No root cause is inferred.

The follow-up changes refactoring dispatch, receipt binding and validation in
both candidate and final workspaces. See [the test boundaries](docs/F15-P0.md).
Local checks on the follow-up working tree based on the head above used
macOS arm64, Python 3.13.17, Temurin 21.0.4 and Maven 3.9.11. All counts below
had zero skips. The locked backend ran pytest backend/tests (41), pytest
tests/language_adapters/test_f15*.py with backend configuration (30), and
tests/contracts/run_checks.py in the contract environment passed 55. The
export check passed. npm run check passed 72 and built the frontend.
python3 -B experiments/java-pilot/reproduce.py passed 10 with five V0 files
and the fixed test seal verified before and after. Governance unittest
discovery passed 91. Compose configuration, Ruff and git diff --check passed.

Local full image build stopped at the x64 .NET restore (exit 133 on ARM).
The macOS host lacks Linux sandbox support. In a Linux ARM worker the
java-python image returned SANDBOX_UNSAFE (exit 30) before baseline tests.
All three test_f15_tool.py cases failed locally. No isolation setting changed.
Use the [current PR checks](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/146/checks)
for the new revision. Main CI is pending merge. No new cloud request was made.
Live model corrections and a combined mixed-component archive remain unverified. No release
acceptance, closure or rotation. Continue #35 before activating #36.


### Follow-up to the first #147 CI run

At 7e9c9454dc9d40ac02d3be3a7b5ecb233625aab1 the [Linux run](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/51754486535/job/159994802541)
passed 110 of 111 tests with zero skips. The Python expression case reached
the owner ZIP. The atomic case stopped before transport. A separate two-method
reproduction measured 6,032 bytes including the provider reserve against the
6,000 limit. The correction sends identical context fields once and keeps
per-target differences ordered. The dispatch test reconstructs both original
contexts. The provider limit is unchanged. Local Docker Desktop exposed
extra network interfaces even with networking disabled, so the Linux guest
correctly refused that local environment. See the PR for the next CI result.
