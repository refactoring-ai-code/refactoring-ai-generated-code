"""Bind frozen Java pilot execution to the source bytes in a candidate derivative."""

import json
from dataclasses import dataclass, field

from backend.core.schemas.models import Scope
from backend.core.schemas.validation import canonical_sha256
from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.sandbox.docker import DockerSandbox, RuntimeResult
from backend.validation.sandbox.service import FrozenTests, _encode, _outcome
from backend.validation.test_adapters.java_evidence import PilotEvidence, pilot_evidence
from backend.validation.test_adapters.java_pilot import (
    CHARACTERIZATION_TEST,
    FIXED_TEST,
    POM,
    SOURCE,
    command,
    verified_inputs,
)
from backend.validation.test_adapters.java_reports import (
    Coverage,
    observed_coverage,
    observed_tests,
)


@dataclass(frozen=True, slots=True)
class JavaPilot:
    """Trusted input paths for the existing sealed, offline Java inventory pilot."""

    source: str
    pom: str
    fixed_test: str
    frozen: FrozenTests
    characterization: bytes | None = field(default=None, repr=False)

    def prepare(
        self, baseline: dict[str, bytes], candidate: dict[str, bytes],
    ) -> tuple[dict[str, bytes], dict[str, bytes]]:
        mapping = {SOURCE: self.source, POM: self.pom, FIXED_TEST: self.fixed_test}
        if len(set(mapping.values())) != len(mapping) or set(baseline) != set(mapping.values()):
            raise SnapshotCorrupt("PILOT_INVENTORY_UNSUPPORTED")
        before, _ = verified_inputs(
            {path: baseline[name] for path, name in mapping.items()},
            "characterize", self.characterization,
        )
        after, _ = verified_inputs(
            {path: candidate[name] for path, name in mapping.items()},
            "test", self.characterization,
        )
        expected = {FIXED_TEST, CHARACTERIZATION_TEST} if self.characterization else {FIXED_TEST}
        before_seal = self.frozen.verify(before)
        after_seal = self.frozen.verify(after)
        manifest = json.loads(self.frozen.manifest)
        if (
            set(before_seal) != expected
            or after_seal != before_seal
            or manifest.get("case_ids") != self.frozen.suite.case_ids
        ):
            raise SnapshotCorrupt("FROZEN_SUITE_MISMATCH")
        return before, after


def execute_pilot(
    runtime: DockerSandbox, scope: Scope, files: dict[str, bytes], frozen: FrozenTests,
    operation: str, *, subject: str, baseline: bool,
) -> tuple[RuntimeResult, PilotEvidence, Coverage, bytes]:
    collect = operation == "test"
    characterization = files.get(CHARACTERIZATION_TEST) if collect else None
    inputs = {path: data for path, data in files.items() if path != CHARACTERIZATION_TEST}
    staged, hashes = verified_inputs(inputs, operation, characterization)
    if collect:
        frozen.verify(staged)
    argv = command(operation)
    command_hash = canonical_sha256(list(argv))
    payload = _encode(argv, staged, hashes, collect_java_reports=collect)
    result = (
        runtime.execute(payload, collect_java_reports=True) if collect else runtime.execute(payload)
    )
    tests = observed_tests(result, operation, frozen.suite.case_ids if collect else None)
    outcome = _outcome(
        scope, operation, result, command_hash, scope.baseline_sha256, subject,
        frozen.suite.sha256, behavior_status=tests.outcome,
    )
    proof = pilot_evidence(
        outcome.evidence, result, operation, command_hash, hashes,
        frozen.suite if collect else None, tests, baseline=baseline,
    )
    return result, proof, observed_coverage(result, operation), outcome.receipt
