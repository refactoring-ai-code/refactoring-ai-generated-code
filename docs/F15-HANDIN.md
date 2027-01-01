# F15-HANDIN #37 | Reproducibility kit and demo

Use this kit to check the public records, demonstrate the two approval gates
and assemble a private course submission. No model endpoint, key, account
credit or outbound request is needed for the record checks. No submission
or public release has been authorized.

## Start from a known revision

The code, fixtures and results are pinned to
`897ca0c81618b94f24f98f893c5851bbb74705e3` (acceptance of #36).
Use the **full task merge SHA** from the merged #37 task PR for the kit
itself. During review use its full head instead. Do not use a moving main
or the later acceptance commit as the task revision. In a new empty parent
directory with Git and CPython 3.13 available, run PowerShell as follows.

```powershell
$rev = Read-Host 'Paste the 40-character task revision'
if ($rev -cnotmatch '^[0-9a-f]{40}$') { throw 'Invalid revision' }
git clone --no-checkout https://github.com/refactoring-ai-code/refactoring-ai-generated-code.git kit
if ($LASTEXITCODE) { throw 'Clone failed' }
Set-Location kit
git -c core.autocrlf=input checkout --detach $rev
if ($LASTEXITCODE -or (git rev-parse HEAD) -cne $rev) { throw 'Wrong checkout' }
git diff --exit-code 897ca0c81618b94f24f98f893c5851bbb74705e3 HEAD -- . ':(exclude)docs/**' ':(exclude)README.md' ':(exclude)report.md'
if ($LASTEXITCODE -or (git status --porcelain)) { throw 'Unexpected inputs' }
python --version
python -B docs/handin_demo.py
python -B docs/handin_demo.py --original
python -B -m unittest discover -s experiments/f15
python -B -m unittest discover -s experiments/cloud155
python -B -m unittest discover -s tests/governance
python -B scripts/governance/check_docs.py
python -B scripts/governance/security_check.py
python -B experiments/java-pilot/verify_integrity.py
git diff --check
git diff --cached --check
```

Record each exit code immediately with `$LASTEXITCODE`. Require zero and
inspect skips. See the [run log](../report.md) for the Windows symlink
exception. On Linux use python3 and the same arguments. Preserve LF bytes.
The security check enumerates Git files and needs the checkout.

To make the local course archive after verification, use a fresh destination.
Git exports the committed public tree including source, lockfiles, test
harnesses, metrics, results, prompts that were made public and both reports.
It excludes untracked files, the environment and Git history.

```powershell
$zip = "../genesis-$rev.zip"
if (Test-Path $zip) { throw 'Choose a fresh destination' }
git archive --format=zip --prefix=genesis/ -o $zip $rev
if ($LASTEXITCODE) { throw 'Archive failed' }
Get-FileHash -Algorithm SHA256 $zip
```

Record the full revision and archive digest together outside the repository.
Extract into an empty directory and rerun the demo, F15 record tests and
pilot integrity from genesis/. This source archive differs from each
owner-only product output ZIP. Never substitute it for one.

## Three ways to demonstrate the flow

**1. Inspect real receipts in under a minute.** The [offline reader](handin_demo.py)
checks three SHA-256 pins before displaying any results. Compare the seven
single-language runs and extra Python pair in [local-35](../tests/e2e/f15-p0/local-35.json).
Generation used a real loopback Qwen test adapter. Both owner decisions
and reviewed effects were simulated. Java uses a positive variant, separate
from the unchanged [generation prompt](../experiments/java-pilot/provenance/generation-prompt.txt)
and pilot. Read the source digest and output artifact ID on the same row.
The script narrates the synthetic Python example separately. It never
generates code or records consent.

Use `--original` to inspect the [#35 mixed run](../tests/e2e/f15-p0/mixed-35.json).
The default selects the later offline run under
[post_security_baseline](../results/cloud155.json). Record the inventory,
both gate receipts, subject and artifact ID from **one** run. With authorized
access to that exact output add `--zip PATH` to verify the raw bytes without
extracting them. A mismatch must stop delivery (exit 1). Without those bytes
the demo verifies only the stored records.

**2. Exercise approval and download locally.** Install uv 0.13.7 in an
isolated tools environment and set UV_PROJECT_ENVIRONMENT to a new absolute
path outside the checkout. Use the [backend lock](../backend/uv.lock).
Package installation needs access to the pinned distributions. Once installed
the four cases run offline without Docker. The Windows rehearsal used the
following explicit patch version. Use 3.13.17 for the F06 workflow.

```sh
uv sync --project backend --locked --python 3.13.5
uv run --project backend --python 3.13.5 --no-sync python -B -m pytest -c backend/pyproject.toml --rootdir . -p no:cacheprovider -v tests/validation/test_f15_two_jobs.py
```

The [two-job fixture](../tests/validation/test_f15_two_jobs.py) uses synthetic
tools, provider and test owner. Show first only, second only and both. Compare
the selected edits, unchanged V0, owner download SHA-256 and report artifact ID.
Replays return the same receipt. A changed selection returns 409. A non-owner
gets 404. Combined-only security risk must give REJECTED and no artifact ID.

**3. Rehearse the full Linux product path.** Provision a trusted Linux
amd64 runner following the [F06 workflow](../.github/workflows/f06-tests-acceptance.yml)
through helper setup, including locked dependencies, offline advisory archives,
analyzers and the cpp build contexts. Record actual immutable image IDs. With
the F06 environment active run the following two commands separately. The
second additionally requires the [isolated boundary image](../tests/e2e/f15-p0/boundaries/README.md)
and GENESIS_BOUNDARY_IMAGE_ID. Never give uploaded code the controller socket.
Use the fixed fixtures without live switches.

```sh
uv run --project backend --locked python -B -m pytest -c backend/pyproject.toml --rootdir . -v -ra tests/validation/test_f15_product.py
uv run --project backend --locked python -B -m pytest -c backend/pyproject.toml --rootdir . -v -ra -s tests/validation/f15_eight_roots.py
```

| Step | What the presenter should demonstrate |
|---|---|
| Upload and analyze | [Seven product cases](../tests/validation/test_f15_product.py) submit fixed sources with consent to POST /api/projects. Preserve V0, run the baseline and show the Ruff E712 finding inside Python normalize. |
| Gate 1 | The test owner posts issue-selections. Group findings within the same callable. Keep the signature and surrounding bytes fixed. Missing ranges require context. |
| Patch and test | The fixture supplies an intentionally bad proposal, then removes the redundant equality with True. The backend constructs the diff. Show REJECTED then APPLICABLE after isolated build, tests, finding, coverage and security checks. Record deterministic tool fixes separately from provider jobs. |
| Gate 2 | The test owner reviews choices and posts patch-approval for the matching snapshot. Validate the chosen combination on fresh V0. Only VALIDATED allows download. Check the changed path and solved-unit denominator. |
| Delivery | Compare SHA-256 of the owner ZIP with the artifact ID. In the [mixed probe](../tests/validation/f15_eight_roots.py) match run ID, inventory, subject and ZIP ID in HTML and PDF to JSON and the owner's history row. A damaged report blocks ZIP access with 409. |

The mixed probe is a separate operator-installed profile with test-owner
select and approve calls. It replaces only the reviewed ui/Score.tsx across
eight fixed roots (., service, web, client, dotnet, go, cpp, ui).
Show React/Python HTTP, .NET/Go HTTP and Go/C++ C ABI contracts. A wrong
subject or premature approval must fail. Reconstruct the service between
gates. No arbitrary mixed-repository support or human sign-off follows.

## What can be reproduced

- **P0 evidence.** [#35](F15-P0.md) covers Java, Python, JavaScript,
  TypeScript, C#, Go, C++, local security review and one mixed ZIP.
  The original 17 observations remain in the ledger. [#160](SECURITY-155.md)
  corrected Debian epoch handling and dependency locks. The later pinned
  offline scan reports zero on that cache. Refresh advisories before any
  release and record the new fingerprint separately.
- **Implemented P1.** No current registry task has P1 priority. Former P1
  local AI, PDF, Python, JS/TS and mixed work moved to P0. Count them once.
- **Planned P1.** No P1 item is scheduled in the 34-task plan. General mixed
  uploads and a whole-file experimental comparison have no delivery claim.
- **Public study audit.** [Protocol](../metrics/f15-protocol.json),
  [freeze](../metrics/f15-freeze.json), [summary](../results/f15/summary.json)
  and [record tests](../experiments/f15/test_records.py) join 18 distinct
  Python functions × two worker settings × three pairs = 108 completions.
  Compare source and candidate digests by task and run. One model slot,
  two workers, median 1.245× across three pairs. No general speed guarantee.
  Of 20 selected findings, 18 were missing docstrings. Each run ended at
  zero selected findings while the AST branch proxy rose from 19 to 20.
  Disregard the original broken trace counts. The [independent recheck](../results/f15/coverage-recheck.json)
  covers 46/46 executable statement lines at baseline and 43/43 per result set.
  All 126 stored units × nine examples = 1,134 passed. This cannot prove
  general equivalence or branch coverage.
- **Private replay.** [#36](F15-EXPERIMENT.md) requires the operator's exact
  original generated functions, prompts, tests, scans and stored candidates.
  These bytes are unavailable here. Verify the private hashes against the
  approved study pin before any separately authorized replay. Regeneration
  creates a new study. Never overwrite the frozen ledgers.
- **Cloud history.** [#155](CLOUD-155.md) records 10 validated deliveries in
  14 scenario executions including four initial failures. The 26 requests
  used 4,447 tokens. The earlier 242-token smoke test is separate. Quota
  errors were injected and billing remains unknown. Use only the offline
  limit test here. Do not run the controller.

## Environment and traceability

See [TR](SRS.md) and [EN](SRS_EN.md) FR-045 for the seven paths above,
FR-050 for prompts, hashes and packaging, NFR-04 for comparable measurements
and NFR-16 for tool provenance. Follow the [architecture](ARCHITECTURE.md),
[contract graph](contracts/README.md) and [semantics](contracts/SEMANTICS.md).
Preserve V0, frozen tests, tool/rules/config, image, suite and coverage
scope fingerprints per run. Never carry a baseline result into candidate
or combined validation. Decisions [0005](DECISIONS/0005-f00-research-baseline.md),
[0007](DECISIONS/0007-local-llm-and-approval-authority.md),
[0008](DECISIONS/0008-method-scoped-patch-generation.md),
[0009](DECISIONS/0009-patch-job-provenance.md),
[0010](DECISIONS/0010-mixed-snapshot-verification.md) and
[0011](DECISIONS/0011-local-mixed-delivery.md) govern study provenance,
model roles, unit boundaries, patch origin, inventory and mixed gates respectively.

| Profile | Pins and upstream licenses |
|---|---|
| Public checks | Windows build 26300 x64, i7-12650H (10 cores, 16 threads), 16 GB RAM, PowerShell 7.7.0, Git 2.52.0.windows.1, [CPython](https://docs.python.org/3/license.html) 3.13.5 (PSF). |
| F06 on Ubuntu 24.04 | [Sandbox recipe](../infrastructure/sandbox/Dockerfile), CPython 3.13.17, Temurin [OpenJDK](https://openjdk.org/legal/gplv2+ce.html) 21 (GPLv2 with Classpath Exception), Maven 3.9.11 (Apache-2.0), [Node](https://github.com/nodejs/node/blob/main/LICENSE) 24.22.2 (MIT plus bundled notices), [TypeScript](https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt) 6.0.3 (Apache-2.0). |
| Native profiles | [.NET SDK](https://github.com/dotnet/sdk/blob/main/LICENSE.TXT) 10.0.405 (MIT), [Go](https://go.dev/LICENSE) 1.26.12 (BSD-3-Clause), [LLVM/Clang](https://llvm.org/LICENSE.txt) 19.1.7 (Apache-2.0 with LLVM exceptions), CMake 3.31.6. Use the exact sandbox_image and boundary_image fields for each mixed receipt. |
| Private study | Windows i9-14900K, RX 9070 XT Vulkan, llama.cpp b12774, Ruff 0.17.4, Linux amd64 Docker image pinned in the protocol. [Qwen3-Coder 30B-A3B provenance](DECISIONS/LOCAL_MODEL_PILOT_2026-12-03.md) records Apache-2.0 and the pilot quantization. Pilot metadata alone cannot authenticate a study binary. |

No images, model weights or third-party tool distributions are included.
No repository-wide redistribution license was found at the root. Check
permissions and bundled notices before sharing anything beyond the approved channel.

## Private academic checklist

The #37 assignee coordinates the hand-in. The reserve was 28–31 December
2026. Final due date is 1 January 2027, with no assumed hour or time zone.
Confirm actual receipt requirements with the course authority.

1. In approved private storage prepare the required academic DOCX, matching
   PDF if requested, and permitted identification or declaration forms.
2. Add the approved revision link or source archive, checksum manifest,
   demo notes and redacted test/metric summary. Include owner ZIP and matching
   HTML/PDF/history only with explicit data permission. Exclude credentials,
   private logs, raw responses, unapproved personal data and private inputs.
3. Have the owner verify file names, recipient, access, byte hashes and
   opening of each file. Check course permission before transferring source.
4. Only the authorized submitter may send through the approved private
   channel after separate approval. Keep the timestamp and receipt privately.
   No academic receipt, public release or new assignment is claimed here.
