"""The deep search: run every floor source for each concept and build a Reuse Report.

The engine proposes an outcome per term and never claims more than it can
check. A label match on an ontology term proposes ``extend``, the conservative
outcome; a person or agent changes it to ``reuse`` after comparing the
definitions, and records why on the candidate. A Wikidata item is recorded as a
cross-reference, never as a match.
"""
from __future__ import annotations

import csv
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

import yaml

from .normalize import local_name, normalize_label
from .report import FLOOR_SOURCES, ONTOLOGY_KINDS, ROUTED_TIERS
from .sources import Source

TOP_PER_SOURCE = 5
NOT_IN_THIS_VERSION = "not in v1"

PROPOSED = "label matches an ontology term; extend is proposed until the definitions are compared"
LATER_MATCH = "label matches, but an earlier floor source already gave the proposed match"
NO_LABEL_MATCH = "label does not match the concept"
NOT_ONTOLOGY = "not an ontology term"
WIKIDATA_XREF = "Wikidata item, not an ontology term; recorded as a cross-reference"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize_label(text)).strip("-") or "topic"


def _names(cand: dict) -> set[str]:
    """The normalized names a candidate can match on: its label, the label without a prefix, the IRI's local name."""
    label = cand.get("label", "")
    return {normalize_label(label), normalize_label(label.split(":")[-1]), normalize_label(local_name(cand["iri"]))}


def _keys(concept: dict) -> set[str]:
    return {normalize_label(x) for x in [concept["label"], *concept.get("alt_labels", [])]} - {""}


def _search_term(concept: dict, sources: Sequence[Source], today: str, errors: dict[str, str], top: int) -> dict:
    keys = _keys(concept)
    labels = [concept["label"], *concept.get("alt_labels", [])]
    queries: dict[str, list[str]] = {}
    candidates: list[dict] = []
    xrefs: list[dict] = []
    matched: dict | None = None
    for source in sources:
        result = source.search(labels)
        queries[source.name] = result.queries
        if result.error:
            errors.setdefault(source.name, result.error)
            continue
        kept = result.candidates[:top]
        for cand in result.candidates[top:]:
            if _names(cand) & keys and cand["kind"] in ONTOLOGY_KINDS and matched is None:
                kept.append(cand)  # never drop the candidate that becomes the match
                break
        for cand in kept:
            hit = bool(_names(cand) & keys)
            if cand["kind"] in ONTOLOGY_KINDS and hit:
                accepted, reason = (True, PROPOSED) if matched is None else (False, LATER_MATCH)
                if matched is None:
                    matched = cand
            elif cand["kind"] == "wikidata-item" and hit:
                accepted, reason = False, WIKIDATA_XREF
                xrefs.append({"source": "wikidata", "id": local_name(cand["iri"]), "label": cand["label"],
                              "iri": cand["iri"], "description": cand.get("definition", "")})
            else:
                accepted, reason = False, NO_LABEL_MATCH if cand["kind"] in ONTOLOGY_KINDS or not hit else NOT_ONTOLOGY
            candidates.append({**cand, "accepted": accepted, "reason": reason})
    term = {"label": concept["label"], "alt_labels": list(concept.get("alt_labels", []))}
    if concept.get("definition"):
        term["definition"] = concept["definition"]
    term["searched_at"] = today
    term["outcome"] = "extend" if matched else "none_found"
    if matched:
        term["matched_iri"] = matched["iri"]
    term.update(queries=queries, candidates=candidates, cross_references=xrefs)
    return term


def _sources_record(errors: dict[str, str], ran: Iterable[str]) -> list[dict]:
    names = list(ran)
    records = []
    for name in names:
        records.append({"name": name, "ran": False, "reason": errors[name]} if name in errors
                       else {"name": name, "ran": True})
    for name in FLOOR_SOURCES:
        if name not in names:
            records.append({"name": name, "ran": False, "reason": "source not configured"})
    records += [{"name": name, "ran": False, "reason": NOT_IN_THIS_VERSION} for name in ROUTED_TIERS]
    return records


NOT_RUN_FOR_EARLIER_TERMS = "not run for the earlier terms"


def _merge_sources(old: list[dict], new: list[dict]) -> list[dict]:
    """A source counts as run only if it ran for the old terms and for the new ones."""
    by_name = {s["name"]: dict(s) for s in old}
    for s in new:
        prev = by_name.get(s["name"])
        if prev is None:
            by_name[s["name"]] = {"name": s["name"], "ran": False, "reason": NOT_RUN_FOR_EARLIER_TERMS}
        elif prev.get("ran") and not s.get("ran"):
            by_name[s["name"]] = dict(s)
    return list(by_name.values())


def discover(topic: str | None, concepts: Sequence[dict], sources: Sequence[Source], *, today: str,
             tool_version: str, open_log: Iterable[str] = (), existing: dict | None = None,
             top: int = TOP_PER_SOURCE) -> dict:
    """Search every concept in every source and return the report (or ``existing`` with the new terms added)."""
    errors: dict[str, str] = {}
    known = {normalize_label(t["label"]) for t in (existing or {}).get("terms", [])}
    new_terms = [_search_term(c, sources, today, errors, top) for c in concepts
                 if normalize_label(c["label"]) not in known]
    sources_run = _sources_record(errors, [s.name for s in sources])
    all_keys = set().union(*(_keys(c) for c in concepts)) if concepts else set()
    covered = [label for label in open_log if normalize_label(label) in all_keys]
    if existing:
        report = dict(existing)
        report["terms"] = [*existing["terms"], *new_terms]
        # With no new terms nothing was searched, so the old source record stands as it is.
        if new_terms:
            report["sources"] = _merge_sources(existing["sources"], sources_run)
        report["logged_terms_covered"] = list(dict.fromkeys([*existing.get("logged_terms_covered", []), *covered]))
        return report
    return {"topic": topic, "slug": slugify(topic or "topic"), "searched_at": today, "tool_version": tool_version,
            "sources": sources_run, "terms": new_terms, "logged_terms_covered": covered}


def read_concepts(path: Path) -> list[dict]:
    """Concepts from YAML (a list, or a mapping with ``concepts``) or CSV (label, alt_labels split by ';', definition)."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8") as fh:
            return [{"label": row["label"].strip(),
                     "alt_labels": [a.strip() for a in (row.get("alt_labels") or "").split(";") if a.strip()],
                     "definition": (row.get("definition") or "").strip()}
                    for row in csv.DictReader(fh) if (row.get("label") or "").strip()]
    data = yaml.safe_load(path.read_text("utf-8")) or []
    items = data.get("concepts", []) if isinstance(data, dict) else data
    concepts = [{"label": str(i).strip(), "alt_labels": []} if not isinstance(i, dict)
                else {"label": str(i["label"]).strip(), "alt_labels": [str(a) for a in i.get("alt_labels", [])],
                      "definition": str(i.get("definition", ""))} for i in items]
    return [c for c in concepts if c["label"]]


def read_log(path: Path) -> list[str]:
    """Open unsearched-log labels: a YAML or JSON list (of labels, or of rows with ``label``), or one label per line."""
    text = Path(path).read_text("utf-8")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        data = None
    if isinstance(data, list):
        return [str(i["label"] if isinstance(i, dict) else i) for i in data]
    return [line.strip() for line in text.splitlines() if line.strip()]
