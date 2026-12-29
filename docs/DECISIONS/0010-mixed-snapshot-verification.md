# ADR 0010 — Mixed snapshot verification and release gates

Status: local implementation for review under F15-P0 #35. Publication is pending.
This decision extends [ADR 0008](0008-method-scoped-patch-generation.md)
and [ADR 0009](0009-patch-job-provenance.md) for FR-040, FR-041 and FR-051–053.

## Why this changes verification

A successful test of a routed component only covers the inputs that reached
its sandbox. The React UI and the standalone TypeScript component can share
a language and still have different owners, builds and test responsibilities.
A Java pilot seal covers exactly one source, one descriptor and its fixed test.
The worker must reject a larger inventory before dispatch and on replay.

## Decision

1. Read V0 through the authenticated snapshot store. Bind the owner, project,
   version, analysis, run, source revision, baseline hash and selected issues
   to a versioned inventory. Keep content hashes and the snapshot manifest
   hash distinct. Only a trusted operator supplies the dependency graph and
   frozen suites. A client cannot supply an assurance result.
2. Use a separate profile for each routed root. Require a unique adapter,
   owned source paths, exact frozen file hashes and the original case IDs.
   Reject duplicate ownership, unaccounted roots, unverified links and test
   changes. Keep manifests, lockfiles and unrouted assets unchanged.
3. Validate each candidate independently against V0. After the second approval,
   replay only the approved diffs on a fresh V0 with conflict detection.
   Compute one digest over the complete sorted path and content hash inventory.
   Every component, including unchanged dependants, must run on its projection
   of that derivative. No runner receives files owned by another component.
4. Require matching build environments, completed tests, comparable coverage,
   static analysis and security evidence. Every cross-root contract needs
   independent execution against both endpoints of the final derivative.
   Fixture probes show that the test harness can detect errors. They cannot
   attest to the behavior of an arbitrary uploaded implementation.
5. Bind all evidence references, approvals, candidate IDs, selection and ZIP
   digest to the same owner and run. Recheck consent and ownership on replay
   and download. A missing check keeps the result unverified. An observed
   regression blocks release. Only the existing finalization transaction
   may publish one owner-only artifact with matching HTML, PDF and history.

## Java in the mixed regression runner

The root Java component must match the accepted uploaded source and fixed
test paths. The runner loads the pinned characterization independently,
verifies the suite and prepares only the source, POM and fixed test for the
pilot. Each component is still checked against the common derivative.
A second unsealed TypeScript UI blocks the original eight-root fixture.
The seven-root probe uses a separate input assembled before upload. It
never drops files from an existing snapshot.

## Service declarations

Reject duplicate JSON keys and repeated directed contracts across manifests.
A declaration describes an interface to test. It cannot attest that the
interface passed. The React candidate uses a separate frontend-locked test
environment. Its loopback results cannot unlock an uploaded UI component.

## Implementation boundary

[Mixed verification](../../backend/validation/finalize/mixed.py) runs after
a trusted caller supplies a candidate derivative. Its selection identifier
binds inputs within the test session. It cannot prove that a user approved
those inputs. The internal ZIP rehearsal is limited to independent Python,
JavaScript and TypeScript roots with clean comparable profiles. It returns
no product approval, publication record or download link. Mixed Java, native
and UI releases stay closed pending persisted multi-suite approvals, boundary
receipts and report binding. The existing single-component path is preserved.

[Inventory tests](../../tests/validation/test_f15_inventory.py) exercise a
three-root combination, rollback conditions and archive bytes.
[Boundary checks](../../tests/e2e/f15-p0/boundaries/README.md) cover the
fixed examples in a separate offline controller. A failed preview has no
persistent state to roll back. Removing this internal path leaves existing
single-profile records and API schemas unchanged.
