"""Hub index entries: one line per searched term, pointing at its Reuse Report.

ontology-hub publishes the entries as ``reuse/index.json``. The ontology-hub
floor source and the run-time lookup read them, so a term searched once is
found again, including a "none found" result.
"""
from __future__ import annotations

from .normalize import normalize_label


def index_entries(report: dict, *, report_url: str, prefix: str | None, listed: bool) -> list[dict]:
    """The entries for every term of a valid, complete report."""
    entries = []
    for term in report["terms"]:
        iri = term.get("matched_iri")
        kind = next((c["kind"] for c in term.get("candidates", []) if c["iri"] == iri), None) if iri else None
        entries.append({"normalized_label": normalize_label(term["label"]), "label": term["label"],
                        "outcome": term["outcome"], "matched_iri": iri, "kind": kind, "report": report_url,
                        "searched_at": term["searched_at"], "prefix": prefix, "listed": listed})
    return entries


def merge_index(index: dict, entries: list[dict]) -> dict:
    """Add the entries; an entry replaces an older one for the same label from the same report."""
    new_keys = {(e["normalized_label"], e["report"]) for e in entries}
    kept = [e for e in index.get("entries", []) if (e.get("normalized_label"), e.get("report")) not in new_keys]
    return {**index, "entries": kept + entries}
