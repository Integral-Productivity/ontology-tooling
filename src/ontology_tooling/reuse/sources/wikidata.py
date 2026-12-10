"""Wikidata entity search (``wbsearchentities``).

Endpoint: ``https://www.wikidata.org/w/api.php?action=wbsearchentities``, no key.
Wikidata items are not ontology terms: they are recorded as cross-references,
never as reuse or extend.
"""
from __future__ import annotations

from urllib.parse import urlencode

from .base import TIMEOUT, Fetch, Source, candidate, fetch_json

WIKIDATA_API = "https://www.wikidata.org/w/api.php"


class WikidataSource(Source):
    name = "wikidata"

    def __init__(self, base_url: str = WIKIDATA_API, fetch: Fetch = fetch_json, limit: int = 5):
        self.base_url, self.fetch, self.limit = base_url, fetch, limit

    def _search_one(self, query: str) -> list[dict]:
        params = {"action": "wbsearchentities", "search": query, "language": "en", "uselang": "en",
                  "type": "item", "limit": self.limit, "format": "json"}
        data = self.fetch(f"{self.base_url}?{urlencode(params)}", timeout=TIMEOUT)
        if not isinstance(data, dict) or "search" not in data:
            raise ValueError("Wikidata answer has no 'search'")
        return [candidate(self.name, hit.get("concepturi") or f"http://www.wikidata.org/entity/{hit['id']}",
                          hit.get("label", hit["id"]), "wikidata-item", hit.get("description", ""), "wikidata")
                for hit in data["search"]]
