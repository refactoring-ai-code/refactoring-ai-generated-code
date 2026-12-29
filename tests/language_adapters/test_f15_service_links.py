"""Cross-root contract identity must survive parsing and replay."""

import pytest

from backend.storage.source_snapshots import SnapshotCorrupt
from backend.validation.finalize.mixed import Boundary, _verify_links

LINK = b'{"from":"ui","to":"service","boundary":"score"}'
EDGE = Boundary("ui", "service", "score")
MANIFEST = b'{"observations":[' + LINK + b']}'


@pytest.mark.parametrize(
    "content",
    [
        b'{"observations":[],"observations":[' + LINK + b']}',
        b'{"observations":[{"to":"unreviewed","from":"ui","to":"service","boundary":"score"}]}',
        b'{"observations":[' + LINK + b',' + LINK + b']}',
    ],
)
def test_ambiguous_service_links_rejected(content):
    with pytest.raises(SnapshotCorrupt, match="Unverified service boundary"):
        _verify_links({"service-links.json": content}, (EDGE,))


def test_duplicate_edge_across_distinct_manifests_rejected():
    files = {"service-links.json": MANIFEST}
    _verify_links(files, (EDGE,))
    with pytest.raises(SnapshotCorrupt, match="Unverified service boundary"):
        _verify_links({**files, "ui/service-links.json": MANIFEST}, (EDGE,))
