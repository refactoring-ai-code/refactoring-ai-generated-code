"""Reconstruct a trusted, single-component validation profile from its persisted seal."""

import json
from hashlib import sha256

from backend.core.schemas.models import TestSuite
from backend.language_adapters.router import route
from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.sandbox.service import FrozenTests
from backend.validation.test_adapters.java_pilot import (
    FIXED_TEST,
    POM,
    UPLOADED_POM,
    UPLOADED_SOURCE,
)

from .pilot import JavaPilot
from .scripts import ScriptPilot
from .service import CppPilot, CSharpPilot, GoPilot

_PROFILES = {
    "CSHARP": ("csharp", CSharpPilot),
    "GO": ("go", GoPilot),
    "CPP": ("cpp", CppPilot),
    "PYTHON": ("python", ScriptPilot),
    "JAVASCRIPT": ("jsts", ScriptPilot),
    "TYPESCRIPT": ("jsts", ScriptPilot),
}


def resolve_profile(metadata, sources, manifest, suites):
    from backend.api.issue_analysis import PILOT_SUITE_SHA256, _pilot_inputs

    if sha256(manifest).hexdigest() == PILOT_SUITE_SHA256:
        frozen, characterization = _pilot_inputs()
        pom = POM if POM in sources else UPLOADED_POM
        profile = JavaPilot(UPLOADED_SOURCE, pom, FIXED_TEST, frozen, characterization)
    else:
        _, profile = component_profile(metadata, sources, manifest)
    if profile.frozen.manifest != manifest or profile.frozen.suite not in suites:
        raise SnapshotCorrupt("Suite differs from Gate 1.")
    return profile


def profile_kwargs(profile):
    if profile is None or isinstance(profile, JavaPilot):
        return {"pilot": profile}
    if isinstance(profile, ScriptPilot):
        return {"script": profile}
    return {_PROFILES[profile.component.language][0]: profile}


def component_profile(metadata, sources, manifest):
    components = route(metadata["manifest"]).components
    if len(components) != 1 or components[0].language not in _PROFILES:
        raise SnapshotCorrupt("A single supported component is required for this suite.")
    component, = components
    key, profile_type = _PROFILES[component.language]
    digest = sha256(manifest).hexdigest()
    try:
        cases = json.loads(manifest)["case_ids"]
        if not cases or len(set(cases)) != len(cases):
            raise ValueError
        suite = TestSuite(id="suite:" + digest, sha256=digest, case_ids=cases)
    except (TypeError, ValueError, KeyError) as error:
        raise SnapshotCorrupt("Invalid suite case inventory.") from error
    frozen = FrozenTests(suite, manifest)
    tests = frozen.verify(sources)
    if not set(tests) <= set(component.paths):
        raise SnapshotCorrupt("Frozen test outside component.")
    return key, profile_type(component, frozen)


def quality_paths(profile):
    prefix = profile.component.root
    files = profile.component.paths
    if isinstance(profile, ScriptPilot):
        return tuple(sorted(files))
    return tuple(sorted(
        path for path in files
        if not path.removeprefix(prefix + "/" if prefix else "").startswith("tests/")
        and not path.endswith("_test.go")
        and (not isinstance(profile, CppPilot) or path.endswith((".cpp", ".cxx", ".cc")))
    ))
