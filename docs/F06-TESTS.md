# F06-TESTS Java pilot build, test and coverage evidence

[F06-TESTS #17](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/issues/17) implements FR-020 through FR-022 and NFR-04 for the Inventory pilot. The [Java sandbox scope and hosted workflow](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/76) entered main at `f59deb7b4873c8fdc37282d306b0150a713c2132`.

## Operator entry point

The [sandbox worker](../backend/workers/sandbox.py) accepts a trusted request with `actor_id`, `scope`, `java_pilot: true` and an `operation`. The run must reference the authenticated actor's immutable snapshot and current dynamic-execution consent. The pilot profile selects its own command and verifies the exact POM and fixed test bytes.

| Operation | Result |
|---|---|
| `build` | Maven compilation receipt with behavior `UNVERIFIED` and coverage unavailable. |
| `characterize` | Surefire and JaCoCo evidence from the exact sealed V0. The optional `characterization` field supplies one trusted Java test source. A passing run returns a raw UTF-8 `frozen_manifest` and its CIR `TestSuite`. |
| `test` | Re-execute the supplied `frozen` suite and exact manifest. Supply the same `characterization` source for a suite that includes it. Source and suite files are verified before and after execution. |

For a `test` of changed pilot source, the trusted dispatcher can supply `baseline_scope` for a fresh run bound to the sealed V0 snapshot and the same actor. The worker verifies that run's consent and source, then executes V0 before testing the changed source. The two sandbox executions each have their own time limit. The response includes the baseline CIR bundle separately as `baseline_evidence`.

Build the image on a Linux Docker worker that meets the [isolation requirements](F06-SANDBOX.md). The same operator interface is used by the hosted acceptance suite.

```sh
docker build --tag genesis-sandbox:f06-tests infrastructure/sandbox
export GENESIS_SANDBOX_IMAGE_ID="$(docker image inspect --format '{{.Id}}' genesis-sandbox:f06-tests)"
uv run --project backend --locked python -m backend.workers.sandbox < request.json
```

The guest uses Eclipse Temurin 21.0.9+10 and Maven 3.9.11 from the pinned Maven image. The sealed POM supplies JUnit 5.12.2 and Surefire 3.5.3. JaCoCo 0.8.13 is selected by the guest command. Maven uses the image's offline cache. The guest runs the following commands under the existing CPU, memory, process and network limits.

```sh
mvn -B -ntp -o -Dmaven.repo.local=/opt/genesis/maven \
  -f experiments/original-ai-code/java-inventory-v0/pom.xml -Dmaven.test.skip=true compile
mvn -B -ntp -o -Dmaven.repo.local=/opt/genesis/maven \
  -f experiments/original-ai-code/java-inventory-v0/pom.xml \
  org.jacoco:jacoco-maven-plugin:0.8.13:prepare-agent test \
  org.jacoco:jacoco-maven-plugin:0.8.13:report
```

## Discovery, freezing and coverage

The adapter derives each `case:` ID from the canonical SHA-256 of its Surefire classname and testcase name. Outcome and traversal order do not enter the ID. Suite counts must agree with their testcase rows. Re-execution must match the entire frozen case inventory. Failure and error cases remain distinct in the normalized evidence and both contribute to the failed count. Skips produce `UNVERIFIED`. Missing or malformed reports, zero tests and unavailable tools have explicit reasons.

An observed case failure on sealed V0 is recorded as `BASELINE_TEST_FAILURE`. A case failure on changed source is recorded as `REGRESSION` in both the normalized worker response and the CIR `TestResult` when V0 passed with the same suite hash, tool configuration and environment. The response identifies that baseline test result. Without comparable baseline evidence, a case failure on changed source retains outcome `FAILED` and reason `BASELINE_COMPARISON_UNVERIFIED`.

The added case observes that `sku` and `SKU` retain separate stock after ordering. The worker added it to a derivative of the verified V0 and sealed the combined inventory only after all 11 cases passed. The [test source](../tests/validation/characterization/InventoryCharacterizationTest.java) has SHA-256 `b0eba54ba6ebdf17a5fa50239e806fc20db32a218eeffe151823c8a5db39d810`. The [suite manifest](../tests/validation/characterization/frozen-suite.json) has SHA-256 `525ec7bf9deb64e9e867df6d845ca2d39d68fffb71282c37670f2d30e7343e4d`.

The runner collects only Surefire `TEST-*.xml` and JaCoCo `jacoco.xml` from the pilot's output directories. It opens regular files beneath verified directory descriptors and applies per-file, aggregate and file-count limits. Raw XML stays in the trusted worker's memory. The parser rejects external XML declarations and strips the exact JaCoCo format declaration before parsing without a DTD. The response includes normalized case IDs, aggregate coverage and reported-file digests. Build/test process logs are discarded.

JaCoCo LINE coverage counts executable lines in [Inventory.java](../experiments/original-ai-code/java-inventory-v0/src/main/java/org/genesis/pilot/Inventory.java). The worker verifies covered and missed line counts against the report's source-file counter and compares their ratio with the 80% target. A missing measurement carries a reason. A zero denominator produces an inapplicable value. This metric only measures execution of those lines. Behavioral claims are limited to the observed tests.

The receipt binds the actual source manifest, source inventory fingerprint, Git revision, isolated image, environment and command. The CIR bundle keeps build capability, test results and the coverage metric distinct and validates scope, suite, evidence and tool provenance with `validate_bundle`. The normalized coverage artifact includes the executable-line denominator. CIR's metric denominator field is reserved for attempt populations.

## Local observations

| Evidence | Observed value |
|---|---|
| Toolchain | Docker Engine 29.7.2 on Ubuntu WSL, cgroup v2, built-in seccomp, Temurin 21.0.9+10, Maven 3.9.11, JUnit 5.12.2, Surefire 3.5.3, JaCoCo 0.8.13 |
| Image ID | `sha256:f548b1255f90d51693f68f3d5dd1473b63e81d471405ad17e506845b9ef27ba9` |
| Environment fingerprint | `43fda1b3d0aff08fa2fb4521dc98fe91662fd20e8fde967fde4a4258e97fae37` |
| Command fingerprint | `b92a9d850e1cec2d3b5adfcfdae987802267c96f5f00915ef4b9ab0de3a64b75` |
| V0 snapshot manifest | `482c4f9b9b58437ebc3cddd01065579e04d95e54659efbd5e0df1b6aa1ce0b1e` |
| V0 source inventory fingerprint | `e5d0ec4ed3a4c3c39f7ad2529ed463fff3681906f031b2701aa4994d932a5769` |
| Full V0 JUnit suite | 11 passed, 0 failed, 0 skipped, exit 0 |
| Inventory LINE coverage | 27 covered, 0 missed, 27 executable. 100%, target met. |
| Original V0 and fixed tests | Raw byte verification passed before and after the run. |

The task checks and historical predecessor evidence are recorded in the [handoff report](../report.md).

| Original delivery status | Evidence |
|---|---|
| `LOCAL_VERIFIED` | PASS. The [commit-pinned handoff report](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/blob/e3a18d79656fe4069b927994550059441e4f33b3/report.md) records the local commands and results. |
| `HOSTED_VERIFIED` | PASS. The [implementation PR](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/77) passed eight checks. The [implementation merge](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/commit/0e8ee75f2215e2bc7c6c17eda40736e02f7a69d5/checks) passed seven. |
| `HANDOFF_ACCEPTED` | Recorded in [PR #78](https://github.com/refactoring-ai-code/refactoring-ai-generated-code/pull/78). |
