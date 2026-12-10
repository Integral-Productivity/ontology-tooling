"""The saved label list of the floor vocabularies (``floor-labels.json``).

The list is built by ``ontology-tooling floor-labels`` and published by
ontology-hub. Terms with ``hub: true`` come from our own hub ontologies; the
ontology-hub source searches those, so this source keeps to the vocabularies.
"""
from __future__ import annotations

from ..normalize import normalize_label
from .base import Source, candidate


def floor_matches(floor: dict, query: str, hub: bool) -> list[dict]:
    key = normalize_label(query)
    return [t for t in floor.get("terms", []) if bool(t.get("hub")) == hub and key in t.get("normalized", [])]


def floor_candidate(source: str, term: dict) -> dict:
    label = (term.get("labels") or term.get("alt_labels") or [term["iri"]])[0]
    return candidate(source, term["iri"], label, term["kind"], term.get("definition", ""), term.get("vocabulary"))


class FloorLabelsSource(Source):
    name = "floor-labels"

    def __init__(self, floor: dict):
        self.floor = floor

    def _search_one(self, query: str) -> list[dict]:
        return [floor_candidate(self.name, t) for t in floor_matches(self.floor, query, hub=False)]
