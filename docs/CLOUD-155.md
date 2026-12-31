# Cloud matrix for #155

[Receipts](../results/cloud155.json) bind Qwen4-Max response hashes, usage,
attempts, approved ZIP IDs and the post-remediation mixed check.
The execution used operator-confirmed free-only Singapore workspace access.
No Token Plan, credentials, response text or application source is in the ledger.
The 26 responses consumed 3,411 input and 1,036 output tokens (4,447 of
15,000). Cumulative provider wait was 52.766 s. Billing was unavailable.
The earlier 242-token connection check belongs to #35.

## Outcomes

14 scenario executions started. 10 reached validated delivery and 4 failed.
The first pass used line-number maps. Go, C#, JavaScript and the paired
Python case stopped before delivery (HTTP 409). Java's initial negative
example failed compilation. The second pass constrained output to ordered
lines. All five selected runs passed, including a Java behavior regression
and a Python pair with one rejected attempt and a successful retry.
The C# request for a negative control yielded a working candidate. A separate
third pass specified an unambiguous mutation and verified rejection and retry.

Each of Java, Go, C#, C++, Python, JavaScript and TypeScript therefore has a
real generated behavior regression rejected by tests followed by a validated
candidate. Negative controls deliberately solicit incorrect behavior.
These are targeted integration tests, not a natural model success rate.
The Java case uses the positive pilot variant only. The original pilot was
not edited. The product fixture simulates prior review and owner actions.
Both approval APIs, owner-only download, byte preservation of V0, unit
counts, HTML, PDF and history are checked before a validated record prints.
The fixture's historical LOCAL_RESULT prefix identifies its shared test
harness. Its generation adapter was replaced with the real workspace API.

Quota handling is a separate fault test. The operator ceiling blocks
requests before transport and stops on a provider error. The existing
test_rate_limit_restart_and_transport_ceiling exercised injected HTTP 429,
restart, timeout and terminal failure. No real account exhaustion was induced.
The post-fix eight-root offline run, epoch assertion and retry test all
passed. The live fixtures used the pre-remediation pin. See
[security CI](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/actions/runs/52869766881).
No security result from an earlier run was rewritten.

## Operator replay

Only use a trusted test controller on a private machine with the trusted
genesis-checks:862889 image and genesis-sandbox:security155 built from the
corrected profile. The controller requires the Docker socket and runs the
fixture with networking disabled. Only the host relay contacts Singapore.
Verify that automatic calls are permitted and free quota only is active.
Use a fresh workspace key via the private terminal prompt. Never send it
to the container or put it in CI. Set GENESIS_FREE_ONLY=1 for this process.
Run python experiments/cloud155/controller.py from the root. The replay
uses the last line-oriented adapter with manual outgoing fixture previews,
per-test counter resets and a conservative size bound. Review every prompt.
Use one process. Ledger accounting lives in the current worktree's private
Git directory and is not an account-wide spending control.
Run python -B -m unittest discover -s experiments/cloud155 for offline limits.
