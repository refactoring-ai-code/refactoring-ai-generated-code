"""CIR helpers shared by the JavaScript and TypeScript observations."""

from dataclasses import dataclass

from backend.language_adapters.python.records import Records as BaseRecords
from backend.language_adapters.python.records import proof as proof
from backend.language_adapters.python.records import provenance as provenance


@dataclass(kw_only=True)
class Records(BaseRecords):
    language: str

    def id(self, kind: str, *parts) -> str:
        return self.identify(kind, self.base["subject_sha256"], self.component_id, *parts)
