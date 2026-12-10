"""The Reuse Report: one YAML format, a JSON Schema, and the outcome rules."""
import copy
import json
from pathlib import Path

import pytest

from ontology_tooling.reuse import ReportError, dump_report, load_report, normalize_label, report_problems

FIXTURES = Path(__file__).parent / "fixtures" / "reuse"


def candidate(source, iri, kind, label="x", accepted=True, reason="label match"):
    return {"source": source, "iri": iri, "label": label, "kind": kind, "definition": "", "accepted": accepted,
            "reason": reason}


def valid_report():
    return {
        "topic": "organizations",
        "slug": "organizations",
        "searched_at": "2026-12-10",
        "tool_version": "0.4.0",
        "sources": [
            {"name": "ontology-hub", "ran": True},
            {"name": "floor-labels", "ran": True},
            {"name": "lov", "ran": True},
            {"name": "wikidata", "ran": True},
            {"name": "ols4", "ran": False, "reason": "not in v1"},
        ],
        "terms": [
            {"label": "organization", "alt_labels": [], "searched_at": "2026-12-10", "outcome": "extend",
             "matched_iri": "http://www.w3.org/ns/org#Organization",
             "queries": {"lov": ["organization"]},
             "candidates": [candidate("lov", "http://www.w3.org/ns/org#Organization", "owl:Class")],
             "cross_references": []},
            {"label": "concept", "alt_labels": ["idea"], "searched_at": "2026-12-10", "outcome": "reuse",
             "matched_iri": "http://www.w3.org/2004/02/skos/core#Concept",
             "queries": {"floor-labels": ["concept", "idea"]},
             "candidates": [candidate("floor-labels", "http://www.w3.org/2004/02/skos/core#Concept", "owl:Class")],
             "cross_references": []},
            {"label": "holon", "alt_labels": [], "searched_at": "2026-12-10", "outcome": "none_found",
             "queries": {"wikidata": ["holon"]}, "candidates": [],
             "cross_references": [{"source": "wikidata", "id": "Q1", "label": "holon"}]},
        ],
        "logged_terms_covered": [],
    }


def test_valid_report_with_each_outcome_round_trips(tmp_path):
    report = valid_report()
    assert report_problems(report) == []
    path = tmp_path / "organizations.reuse.yaml"
    dump_report(report, path)
    assert load_report(path) == report


def test_reuse_backed_only_by_a_wikidata_item_is_rejected():
    report = valid_report()
    holon = report["terms"][2]
    holon.update(outcome="reuse", matched_iri="http://www.wikidata.org/entity/Q1",
                 candidates=[candidate("wikidata", "http://www.wikidata.org/entity/Q1", "wikidata-item")])
    problems = report_problems(report)
    assert any("holon" in p and "ontology term" in p for p in problems), problems


def test_extend_without_matched_iri_is_rejected():
    report = valid_report()
    del report["terms"][0]["matched_iri"]
    problems = report_problems(report)
    assert any("organization" in p and "matched_iri" in p for p in problems), problems


def test_matched_iri_must_be_one_of_the_candidates():
    report = valid_report()
    report["terms"][0]["matched_iri"] = "http://example.org/Other"
    assert any("organization" in p for p in report_problems(report))


def test_source_not_run_needs_a_reason():
    report = valid_report()
    del report["sources"][4]["reason"]
    assert any("ols4" in p for p in report_problems(report))


def test_load_report_raises_with_every_problem(tmp_path):
    report = valid_report()
    del report["terms"][0]["matched_iri"]
    del report["sources"][4]["reason"]
    path = tmp_path / "bad.reuse.yaml"
    dump_report(report, path, validate=False)
    with pytest.raises(ReportError) as err:
        load_report(path)
    assert len(err.value.problems) >= 2


@pytest.mark.parametrize("case", json.loads((FIXTURES / "normalize-cases.json").read_text())["cases"],
                         ids=lambda c: repr(c["input"]))
def test_normalize_label(case):
    assert normalize_label(case["input"]) == case["expected"]


def test_valid_report_is_not_changed_by_validation():
    report = valid_report()
    before = copy.deepcopy(report)
    report_problems(report)
    assert report == before
