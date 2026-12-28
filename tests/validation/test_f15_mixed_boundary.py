"""A component seal cannot authorize an entire mixed V0."""

import pytest
from test_f14_mix_sandbox import ACTOR, CONSENT, UnavailableRuntime, known_suite, seal
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot

from backend.api.issue_analysis import run_analysis
from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.candidates.profiles import resolve_profile


@pytest.mark.parametrize("root", ["service", "client", "web", "dotnet", "go", "cpp"])
def test_single_seal_cannot_cover_mixed_v0(mixed_snapshot, root):
    snapshots, scope, raw, components = mixed_snapshot
    assert root in components and len(components) == 8
    frozen = seal(raw, *known_suite(root))
    description = snapshots.describe(ACTOR, scope.version_id)
    before = snapshots.download(ACTOR, scope.version_id)
    assert before[0] == scope.baseline_sha256
    runtime = UnavailableRuntime()
    reason = "A single supported component is required"
    with pytest.raises(SnapshotCorrupt, match=reason):
        run_analysis(snapshots, ACTOR, scope.version_id, runtime, CONSENT,
                     component_seal=frozen.manifest)
    assert runtime.files is None
    with pytest.raises(SnapshotCorrupt, match=reason):
        resolve_profile(description, raw, frozen.manifest, [frozen.suite])
    assert snapshots.download(ACTOR, scope.version_id) == before
