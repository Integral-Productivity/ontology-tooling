"""Tests for hub index entries (``ontology-tooling reuse-index-entry``)."""
import json
from pathlib import Path

import pytest
import yaml

from ontology_tooling.cli import main
from ontology_tooling.reuse import dump_report
from ontology_tooling.reuse.index import index_entries, merge_index

HUB = Path(__file__).parent / "fixtures" / "reuse" / "hub"
URL = "https://github.com/example/meta-ontology/blob/main/docs/reuse/panarchy.reuse.yaml"
FLOOR = ("ontology-hub", "floor-labels", "lov", "wikidata")


def report(terms, lov_ran=True):
    sources = [{"name": n, "ran": True} for n in FLOOR if n != "lov"]
    sources.append({"name": "lov", "ran": True} if lov_ran else {"name": "lov", "ran": False, "reason": "timed out"})
    sources += [{"name": n, "ran": False, "reason": "not in v1"} for n in ("ols4", "bioportal", "papers")]
    return {"topic": "panarchy", "slug": "panarchy", "searched_at": "2026-12-10", "tool_version": "0.4.0",
            "sources": sources, "terms": terms, "logged_terms_covered": []}


PANARCHY = {"label": "Panarchy", "alt_labels": [], "searched_at": "2026-12-09", "outcome": "none_found",
            "queries": {}, "candidates": [], "cross_references": []}
ORG = {"label": "organization", "alt_labels": [], "searched_at": "2026-12-10", "outcome": "extend",
       "matched_iri": "http://www.w3.org/ns/org#Organization", "queries": {},
       "candidates": [{"source": "lov", "iri": "http://www.w3.org/ns/org#Organization", "label": "org:Organization",
                       "kind": "owl:Class", "accepted": True, "reason": "label match"}],
       "cross_references": []}


def test_a_none_found_term_gives_an_entry_pointing_at_the_report():
    [entry] = index_entries(report([PANARCHY]), report_url=URL, prefix="/meta/", listed=True)
    assert entry == {"normalized_label": "panarchy", "label": "Panarchy", "outcome": "none_found",
                     "matched_iri": None, "kind": None, "report": URL, "searched_at": "2026-12-09",
                     "prefix": "/meta/", "listed": True}


def test_a_match_carries_its_iri_and_kind():
    [entry] = index_entries(report([ORG]), report_url=URL, prefix=None, listed=True)
    assert (entry["matched_iri"], entry["kind"]) == ("http://www.w3.org/ns/org#Organization", "owl:Class")


def test_merge_replaces_the_same_term_from_the_same_report_and_keeps_others():
    other = {"normalized_label": "panarchy", "report": "https://elsewhere/r.yaml", "outcome": "none_found"}
    old = {"normalized_label": "panarchy", "report": URL, "outcome": "none_found", "searched_at": "2026-11-01"}
    new = {"normalized_label": "panarchy", "report": URL, "outcome": "extend", "searched_at": "2026-12-10"}
    merged = merge_index({"entries": [other, old]}, [new])
    assert merged["entries"] == [other, new]


def run(tmp_path, terms, prefix="/meta/", lov_ran=True, index=None):
    path = tmp_path / "panarchy.reuse.yaml"
    dump_report(report(terms, lov_ran), path, validate=False)
    out = tmp_path / "index.json"
    if index is not None:
        out.write_text(json.dumps(index))
    args = ["reuse-index-entry", str(path), "--report-url", URL, "--index", str(out),
            "--registry", str(HUB / "registry.json")]
    if prefix:
        args += ["--prefix", prefix]
    return main(args), out


def test_cli_writes_entries_into_the_index(tmp_path):
    status, out = run(tmp_path, [PANARCHY, ORG], index={"entries": []})
    assert status == 0
    assert [e["normalized_label"] for e in json.loads(out.read_text())["entries"]] == ["panarchy", "organization"]


def test_an_invalid_report_gives_no_entries_and_status_1(tmp_path):
    bad = {**ORG, "matched_iri": "http://not/a/candidate"}
    status, out = run(tmp_path, [bad])
    assert status == 1 and not out.exists()


def test_an_unlisted_prefix_is_withheld(tmp_path, capsys):
    status, out = run(tmp_path, [PANARCHY], prefix="/secret/")
    assert status == 0 and not out.exists()
    assert "withheld until" in capsys.readouterr().out


def test_an_incomplete_report_gives_no_entries_and_names_the_source(tmp_path, capsys):
    status, out = run(tmp_path, [PANARCHY], lov_ran=False)
    assert status == 1 and not out.exists()
    assert "lov" in capsys.readouterr().err


def test_an_unknown_prefix_is_refused(tmp_path, capsys):
    status, out = run(tmp_path, [PANARCHY], prefix="/nowhere/")
    assert status == 1 and not out.exists()


def test_a_hub_report_without_prefix_is_listed(tmp_path):
    status, out = run(tmp_path, [PANARCHY], prefix=None)
    assert status == 0
    [entry] = json.loads(out.read_text())["entries"]
    assert entry["prefix"] is None and entry["listed"] is True
