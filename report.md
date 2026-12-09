# F13-ADV #31 delivery report

- İsmail Çevik (@ismail-cevik), rotation index 3. Canonical repository ID
  1391020028, branch feature/31-f13-adv and pinned main
  1219d4845698fbb3ad65c1e1210d3354f56dbb4f.
- [Issue #31](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/31)
  [task PR #114](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/114), and [technical report](docs/F13-ADV.md). The one native prerequisite,
  F13-BASIC #30, is VERIFIED_COMPLETE. [Task PR #112](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/112)
  and [acceptance PR #113](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/113)
  are merged. The [pinned report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/2ffef051d847b1bbd217ad035746dd6150e19400/report.md)
  and [technical evidence](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/2ffef051d847b1bbd217ad035746dd6150e19400/docs/F13-BASIC.md)
  record the predecessor's real Java acceptance on PR and main.

## Implementation and acceptance evidence

| Criterion | Implementation and verification |
| --- | --- |
| HTML/PDF parity | Shared report fields in backend/reporting/presentation.py, owner routes in routes.py and multipage renderer in pdf.py. Portable tests check run, source, status, measurements, evidence, N/A, zero, percent and percentage points. |
| Optional evidence-linked AI narration | narrative.py supplies bounded choice metadata and constructs the published statements from verified stored rows. Portable tests cover a permitted selection, bogus choices, invented measurements and identifiers, and omission of private data. The deployed selector is opt-in. |
| ZIP survives PDF failure and retry | The PDF endpoint renders on demand through a read-only projection. The frontend uses independent download controls. The real Java suite asserts the original ZIP bytes, digest and artifact ID during failure and after retry. |
| Owner and retention rules | History and report downloads use existing persisted ownership and expiry checks. The Java suite covers a foreign owner and an expired owner, and verifies the expired summary stays visible. |

## Verification at delivery

- Windows, uv 0.13.7 and locked Python 3.13.17. Focused reporting suite
  PASS (13 tests, 0 skips). Combined backend and reporting suite had
  52 pass and 1 fail (0 skips). As in #30, Windows normalizes a backslash
  path when the existing ZIP test builds the archive. The Linux backend
  result is required.
- Windows, Node 24.22.2 and npm 11.19.1. npm run check PASS (70 tests, 0
  skips, generated contract parity, TypeScript and production build).
- Documentation checks, Ruff, repository security hygiene and original V0 and fixed-test
  integrity passed. Local governance ran 91 tests, of which 89 passed
  and 2 required unavailable Windows symlink privileges.
- Poppler opened and rendered a three-page sample. All pages were inspected
  for legible measurements and identifiers, page breaks and footers.
- Linux governance, documentation, security, frontend, backend, dependency
  audit and applicable real Java and other changed-path checks require
  verification on the final hosted revision. Real model inference was not
  run. The opt-in boundary is exercised with a controlled selector.

Independent review is requested on the task PR. Task merge and main checks
precede the separate acceptance and rotation. The next eligible issue will
be assigned only after verified acceptance.
