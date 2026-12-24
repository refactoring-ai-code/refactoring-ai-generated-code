"""Run a trusted operator's local review against a persisted analysis and owned V0."""

import os
from pathlib import Path

from backend.analyzers.local_llm import LocalReview
from backend.analyzers.security.pipeline import normalize
from backend.analyzers.security.snapshot import InvalidSnapshot
from backend.api.issue_selection import IssueSelections
from backend.core.schemas.models import SourceLocation, Symbol
from backend.validation.candidates.analysis import _scan


async def review_unit(store, actor: str, analysis_id: str, *, reviewer: LocalReview,
                      symbol_id: str, authorized_path: str, masks: frozenset[int]):
    bundle, _ = IssueSelections(store).findings(actor, analysis_id)
    scope = bundle.scope
    records = {r.id: r for r in bundle.records}
    symbol = records.get(symbol_id)
    if not isinstance(symbol, Symbol) or symbol.resolution != "RESOLVED":
        raise InvalidSnapshot("Missing or unresolved review target.")
    loc = records.get(symbol.location_id)
    if (not isinstance(loc, SourceLocation) or loc.resolution != "RESOLVED"
            or loc.path != authorized_path or not any(
                f.id == loc.file_id and f.path == authorized_path
                and not (f.frozen or f.protected_test or f.is_symlink) for f in bundle.files
            )):
        raise InvalidSnapshot("Unauthorized review target.")
    info = store.describe(actor, scope.version_id)
    with store.engine.begin() as db:
        db.exec_driver_sql("BEGIN")
        digest, files = store.verify_files(db, actor, scope.version_id)
    if digest != scope.baseline_sha256:
        raise InvalidSnapshot("Source digest mismatch.")
    cache = os.environ.get("GENESIS_OSV_CACHE")
    receipts = _scan(files, Path(cache) if cache else None, symbol.language)
    scan = normalize(info, files, receipts, approved_scope=scope)
    return await reviewer.review_version(
        store, actor, scan, bundle, symbol_ids=(symbol.id,),
        authorized_paths=frozenset({authorized_path}), additional_masks={authorized_path: masks},
    )
