# F06-TESTS handoff

[F06-TESTS #17](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/17) is delivered by Burkay Çakar (@cakarburkayy), rotation index 0, on `feature/17-f06-tests`. The audited starting point was `37c37c0e4aad0cb6d0e458eb501d0fc554a27d35`. The implementation is based on `f59deb7b4873c8fdc37282d306b0150a713c2132` after the authorized [sandbox scope and hosted CI change](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/76). Native prerequisites #9, #14 and #16 were accepted. The [F06-SANDBOX handoff](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/7334adffc956d27fba9d030bc466d997ec4148ce/report.md) records its historical test and review status.

The [technical report](docs/F06-TESTS.md) describes the Java pilot worker, report boundary, commands, tool versions and separate fingerprints. The tested scope is the Inventory component. The new suite was sealed only after the V0 execution passed.

| Acceptance criterion | Evidence | Result |
|---|---|---|
| Stable baseline case identifiers | 10 original JUnit cases discovered. The extended suite was rerun through the operator worker with the same 11 case IDs. | PASS |
| Characterization passes V0 before freezing | The case-sensitive stock case passed before raw-byte sealing. Suite SHA-256 `525ec7bf9deb64e9e867df6d845ca2d39d68fffb71282c37670f2d30e7343e4d`. | PASS |
| Missing trustworthy tests produces UNVERIFIED | Real build-only and missing-tool runs plus parser tests for absent, zero, oversized, malformed and inconsistent reports and skipped cases. A controlled isolated case failure distinguishes baseline failure from regression under the passing suite. | PASS |
| Business-logic line target reported | JaCoCo measured 27 covered and 0 missed in Inventory.java. The 100% result meets the 80% target. | PASS |

| Local check | Result | Observations |
|---|---|---|
| Focused #17 acceptance | PASS | 12 tests, 0 skips. Eight exercise the Linux Docker worker or its fail-closed entry, four exercise parser and transport contracts. |
| Backend tests | PASS | 39 passed on Ubuntu WSL. |
| CIR contract tests and export | PASS | 55 tests. Export verification confirmed the checked-in CIR artifacts. |
| Ruff | PASS | Changed backend and validation test paths. |
| Governance tests | PASS | 83 passed on Ubuntu WSL. |
| Documentation and repository hygiene | PASS | Windows repository commands. |
| Pilot and final Git review | PASS | Original V0 and fixed tests verified before and after, with no protected-path differences. |

The hosted job `f06-tests-acceptance` runs on Ubuntu and checks the actual sandbox pytest count, names and skips as well as pilot integrity. Hosted results, tested revisions and review state are recorded on the implementation PR when the corresponding GitHub runs complete. The separate acceptance record controls handoff status. The root README state is updated in that record under the scope gate. The conditional next owner is Cafer Kılınç (@caferkilinc).
