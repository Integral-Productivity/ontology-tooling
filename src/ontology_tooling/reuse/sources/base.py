"""The adapter interface, the shared HTTP fetch, and the candidate record.

Every source takes the labels of one concept and returns a ``SourceResult``:
the candidates it found, the query strings it sent, and an error when it could
not answer. A failed source never returns a bare empty list, so a report can
say that the source did not run.

A candidate is a dict with ``source``, ``iri``, ``label``, ``kind``,
``definition`` and, where known, ``vocabulary``. ``kind`` is a CURIE such as
``owl:Class`` or ``skos:Concept`` for ontology terms, and ``wikidata-item`` for
Wikidata items, which are never ontology terms.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from ..normalize import normalize_label

#: A generic client name. It carries no personal or account details.
USER_AGENT = "ontology-tooling (reuse discovery; +https://github.com/Integral-Productivity/ontology-tooling)"
TIMEOUT = 20

Fetch = Callable[..., Any]


def fetch_json(url: str, timeout: float = TIMEOUT) -> Any:
    """GET ``url`` and parse the JSON answer. Raises on a network error, an HTTP error or bad JSON."""
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 (http and https URLs only, set by the caller)
        return json.loads(resp.read().decode("utf-8"))


def read_json(location: str, fetch: Fetch = fetch_json) -> Any:
    """Read JSON from a local path or an http(s) URL."""
    if location.startswith(("http://", "https://")):
        return fetch(location, timeout=TIMEOUT)
    return json.loads(Path(location).read_text("utf-8"))


def unique_queries(labels: Iterable[str]) -> list[str]:
    """The labels to send, once each by normalized form, in the order given."""
    seen, out = set(), []
    for label in labels:
        key = normalize_label(label)
        if key and key not in seen:
            seen.add(key)
            out.append(label.strip())
    return out


@dataclass
class SourceResult:
    source: str
    candidates: list[dict] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    error: str | None = None


class Source:
    """One floor source. Subclasses set ``name`` and implement ``_search_one``."""

    name = "source"

    def _search_one(self, query: str) -> list[dict]:
        raise NotImplementedError

    def search(self, labels: Iterable[str]) -> SourceResult:
        queries = unique_queries(labels)
        candidates: dict[str, dict] = {}
        try:
            for query in queries:
                for cand in self._search_one(query):
                    candidates.setdefault(cand["iri"], cand)
        except Exception as err:  # noqa: BLE001 (any failure means the source did not answer)
            return SourceResult(self.name, [], queries, f"{type(err).__name__}: {err}")
        return SourceResult(self.name, list(candidates.values()), queries)


def candidate(source: str, iri: str, label: str, kind: str, definition: str = "", vocabulary: str | None = None) -> dict:
    cand = {"source": source, "iri": iri, "label": label, "kind": kind, "definition": definition or ""}
    if vocabulary:
        cand["vocabulary"] = vocabulary
    return cand
