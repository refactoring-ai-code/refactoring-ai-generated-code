"""A component seal cannot authorize an entire mixed V0."""

import pytest
from test_f14_mix_sandbox import ACTOR, CONSENT, UnavailableRuntime, known_suite, seal
from test_f14_mix_sandbox import mixed_snapshot as mixed_snapshot

from backend.api.issue_analysis import _pilot_inputs, run_analysis
from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.candidates.profiles import pilot_paths, resolve_profile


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


def test_java_seal_cannot_cover_mixed_v0(mixed_snapshot):
    snapshots, scope, raw, _ = mixed_snapshot
    metadata = snapshots.describe(ACTOR, scope.version_id)
    before = snapshots.download(ACTOR, scope.version_id)
    frozen, _ = _pilot_inputs()
    runtime = UnavailableRuntime()
    with pytest.raises(SnapshotCorrupt, match="exactly the pilot inventory"):
        run_analysis(snapshots, ACTOR, scope.version_id, runtime, CONSENT)
    assert runtime.files is None
    with pytest.raises(SnapshotCorrupt, match="exactly the pilot inventory"):
        resolve_profile(metadata, raw, frozen.manifest, [frozen.suite])
    assert snapshots.download(ACTOR, scope.version_id) == before


def test_java_seal_preserves_source_layout():
    from backend.validation.test_adapters.java_pilot import (
        FIXED_TEST,
        POM,
        SOURCE,
        UPLOADED_POM,
        UPLOADED_SOURCE,
    )

    frozen, _ = _pilot_inputs()
    for source, pom in ((SOURCE, POM), (UPLOADED_SOURCE, UPLOADED_POM)):
        files = dict.fromkeys((source, pom, FIXED_TEST), b"")
        profile = resolve_profile({}, files, frozen.manifest, [frozen.suite])
        assert (profile.source, profile.pom) == (source, pom)
    with pytest.raises(SnapshotCorrupt):
        pilot_paths({**files, SOURCE: b""})
