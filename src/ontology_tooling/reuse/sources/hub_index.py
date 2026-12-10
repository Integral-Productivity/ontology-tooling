"""ontology-hub: earlier Reuse Reports (``reuse/index.json``) and our own public ontologies.

An index entry whose outcome is reuse or extend gives its matched term as a
candidate. Terms of hub-registered ontologies come from the floor label list,
where they carry ``hub: true``.
"""
from __future__ import annotations

from ..normalize import normalize_label
from .base import Source, candidate
from .floor_labels import floor_candidate, floor_matches


class HubIndexSource(Source):
    name = "ontology-hub"

    def __init__(self, index: dict, floor: dict | None = None):
        self.index = index
        self.floor = floor or {}

    def _search_one(self, query: str) -> list[dict]:
        key = normalize_label(query)
        found = [
            candidate(self.name, e["matched_iri"], e.get("label", query), e.get("kind") or "unknown",
                      f"matched in {e['report']}", e.get("prefix"))
            for e in self.index.get("entries", [])
            if e.get("normalized_label") == key and e.get("outcome") in ("reuse", "extend") and e.get("matched_iri")
        ]
        return found + [floor_candidate(self.name, t) for t in floor_matches(self.floor, query, hub=True)]
