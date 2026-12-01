# F07A-SCAN handoff

[F07A-SCAN #18](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/18)
is implemented by Cafer Tayyar Kılınç (@caferkilinc), rotation index 1, on
`feature/18-f07a-scan`. The source audit pins the approved product baseline
`4f740d91ac455e1b56139b2c2f901ee25cda9a85`. Native prerequisites #13 and #15
are accepted. [PR #81](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/81)
established hosted scanner installation; [PR #82](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/82)
recorded the production consumer files. [PR #83](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/83)
recorded the README status permission. [PR #85](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/85)
recorded the backend Dockerfile permission. The current verified PR base is
`62099144a0db2fb61a743fa497c51a067494b1ca`; between the implementation base and this base,
only the #18 README and Dockerfile permissions changed. [F06-TESTS handoff](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/338fcded3246b3f8d2c591d1153a34e1e0538c85/report.md)
is the previous report.

The [technical report](docs/F07A-SCAN.md) documents supported scope, tool
versions, configuration fingerprints, owner session policy and commands.

| Criterion | Local evidence |
|---|---|
| Synthetic secret masked in the UI | Live Chrome used a single-use code, an HttpOnly cookie and a real uploaded snapshot. The security panel showed the real rule and masked value. The permanent bearer was used only by the operator client. |
| Synthetic secret masked in the prompt | The real response's local review prompt showed the mask and no source text. The browser opened that prompt. No provider request was made. |
| Synthetic secret masked in the log | The actual API log had a safe finding count and masked sample; raw marker and bearer were absent. |
| Synthetic secret masked in the report | Chrome downloaded the actual one-page PDF. Its bytes and rendered page showed the mask and rule/advisory references without the raw marker. |
| Rule/advisory references retained | Actual tests preserved the Gitleaks and Semgrep rule IDs and the RustSec advisory. The CIR Evidence and Artifact records were validated on the same snapshot. |
| Unavailable advisory data remains incomplete | Real OSV-Scanner behavior was checked with the offline cache. Missing data, missing tools and inconsistent tool coverage cannot produce a clean scan. |
| Security findings cannot automatically start quality refactoring | Findings validate only as `SECURITY_REVIEW` and `INELIGIBLE`; the real API test left the queue empty. |

| Local check | Result |
|---|---|
| Backend and language adapter suite (local) | PASS — 84 passed, 0 skipped, with Java 21, Maven 3.9.11, PMD/CPD 7.29.0 and Node 24.22.2. |
| Linux x86-64 backend and focused F07A tests | PASS — 46 passed, 0 skipped; all three named real scanner tests passed. |
| Frontend tests and production build | PASS — 49 tests passed and TypeScript/Vite production build passed. |
| Browser session, real scan, prompt export and PDF download | PASS |
| Ruff, governance, documentation, security hygiene and fixed Java pilot bytes | PASS — Ruff, 83 governance tests, documentation links, hygiene and frozen byte checks. Governance checks used a clean export of the staged tree. |
| Backend image and Compose | PASS — the three COPY lines were tested on Linux x86-64, including live and ready health, frontend HTTP, the scan route and both rules files. |
| Published diff scope | PASS — all 24 files pass the trusted path gate at the current main base. The root README changes one Current state paragraph. |

Hosted results for the current revision and independent review state are
recorded in [PR #84](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/84).
The first hosted run found a backend image packaging error; this revision
adds the three COPY lines without changing the scanner behavior. The prior #81 infrastructure checks are
not used as product acceptance. `HANDOFF_ACCEPTED` remains pending. The
conditional next owner is @Yaman-A-E after a verified merge and separate
acceptance record. Protected artifacts, the CIR schema, frozen inputs and
acceptance records are unchanged.
