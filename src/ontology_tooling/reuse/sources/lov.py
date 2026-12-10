"""Linked Open Vocabularies (LOV) term search.

Endpoint: ``https://lov.linkeddata.es/dataset/lov/api/v2/term/search?q=<text>``,
no key. On 2026-12-10 this endpoint answered HTTP 404; the adapter then reports
an error and the source is recorded as not run. The base URL can be changed with
``--lov-url``. Run ``python -m pytest -m live`` to check the endpoint.
"""
from __future__ import annotations

from urllib.parse import urlencode

from .base import TIMEOUT, Fetch, Source, candidate, fetch_json

LOV_SEARCH = "https://lov.linkeddata.es/dataset/lov/api/v2/term/search"
_KINDS = {"class": "owl:Class", "property": "rdf:Property"}


def _first(value):
    return value[0] if isinstance(value, list) and value else value


class LovSource(Source):
    name = "lov"

    def __init__(self, base_url: str = LOV_SEARCH, fetch: Fetch = fetch_json, page_size: int = 10):
        self.base_url, self.fetch, self.page_size = base_url, fetch, page_size

    def _search_one(self, query: str) -> list[dict]:
        url = f"{self.base_url}?{urlencode({'q': query, 'page_size': self.page_size})}"
        data = self.fetch(url, timeout=TIMEOUT)
        if not isinstance(data, dict) or "results" not in data:
            raise ValueError("LOV answer has no 'results'")
        out = []
        for hit in data["results"]:
            iri = _first(hit.get("uri"))
            if not iri:
                continue
            out.append(candidate(self.name, iri, _first(hit.get("prefixedName")) or iri,
                                 _KINDS.get(hit.get("type"), "rdf:Property" if hit.get("type") else "unknown"),
                                 "", _first(hit.get("vocabulary.prefix"))))
        return out
