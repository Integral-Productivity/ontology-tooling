"""Tests for the floor label list builder (``ontology-tooling floor-labels``)."""
import json
from pathlib import Path

from ontology_tooling.cli import main
from ontology_tooling.reuse.floor import build_floor, extract_terms, load_floor_sources
from ontology_tooling.reuse.sources import FloorLabelsSource, HubIndexSource

import rdflib

FIX = Path(__file__).parent / "fixtures" / "reuse"
VOCAB = FIX / "vocab"
HUB = FIX / "hub"


def mini_graph():
    return rdflib.Graph().parse(VOCAB / "mini.ttl")


def by_iri(terms):
    return {t["iri"]: t for t in terms}


def test_extract_keeps_namespace_terms_with_kinds():
    terms = by_iri(extract_terms(mini_graph(), "mini", namespace="http://example.org/mini#"))
    assert set(terms) == {"http://example.org/mini#Widget", "http://example.org/mini#hasPart",
                          "http://example.org/mini#Holon", "http://example.org/mini#unlabeledClass"}
    assert terms["http://example.org/mini#Widget"]["kind"] == "owl:Class"
    assert terms["http://example.org/mini#hasPart"]["kind"] == "owl:ObjectProperty"
    assert terms["http://example.org/mini#Holon"]["kind"] == "skos:Concept"


def test_labels_pref_labels_and_alt_labels_sit_under_one_iri():
    widget = by_iri(extract_terms(mini_graph(), "mini", namespace="http://example.org/mini#"))[
        "http://example.org/mini#Widget"]
    assert widget["labels"] == ["Widget", "Widget Thing"]
    assert widget["alt_labels"] == ["Gadget"]
    assert widget["normalized"] == ["widget", "widget thing", "gadget"]
    assert widget["definition"] == "A small made object."
    assert widget["vocabulary"] == "mini" and widget["hub"] is False


def test_label_falls_back_to_local_name_and_dashes_normalize():
    terms = by_iri(extract_terms(mini_graph(), "mini", namespace="http://example.org/mini#"))
    assert terms["http://example.org/mini#unlabeledClass"]["labels"] == ["unlabeledClass"]
    assert "whole part" in terms["http://example.org/mini#Holon"]["normalized"]


def test_build_adds_public_hub_ontologies_and_skips_unlisted():
    vocabs = load_floor_sources(VOCAB / "floor-sources.yaml")
    registry = json.loads((HUB / "registry.json").read_text())
    floor, problems = build_floor(vocabs, registry, str(HUB), today="2026-12-10")
    assert problems == []
    hub_terms = [t for t in floor["terms"] if t["hub"]]
    assert [t["iri"] for t in hub_terms] == ["https://hub.example.org/meta#Group"]
    assert hub_terms[0]["vocabulary"] == "/meta/"
    names = [s["name"] for s in floor["sources"]]
    assert names == ["mini", "/meta/"]
    assert all(s["term_count"] > 0 and s["fetched_at"] == "2026-12-10" for s in floor["sources"])


def test_a_built_list_feeds_both_floor_sources():
    vocabs = load_floor_sources(VOCAB / "floor-sources.yaml")
    registry = json.loads((HUB / "registry.json").read_text())
    floor, _ = build_floor(vocabs, registry, str(HUB), today="2026-12-10")
    assert FloorLabelsSource(floor).search(["gadget"]).candidates[0]["iri"] == "http://example.org/mini#Widget"
    assert HubIndexSource({"entries": []}, floor).search(["group"]).candidates[0]["vocabulary"] == "/meta/"


def test_a_failed_download_is_named():
    vocabs = [{"name": "gone", "namespace": "http://x/#", "url": str(VOCAB / "missing.ttl"), "format": "turtle"}]
    _, problems = build_floor(vocabs, {"prefixes": {}}, str(HUB), today="d")
    assert len(problems) == 1 and problems[0].startswith("gone:")


def test_a_zero_term_count_is_a_problem():
    vocabs = [{"name": "empty", "namespace": "http://example.org/", "url": str(VOCAB / "empty.ttl"), "format": "turtle"}]
    _, problems = build_floor(vocabs, {"prefixes": {}}, str(HUB), today="d")
    assert problems == ["empty: no terms found"]


def test_cli_writes_the_list(tmp_path, capsys):
    out = tmp_path / "floor-labels.json"
    status = main(["floor-labels", "--sources", str(VOCAB / "floor-sources.yaml"),
                   "--registry", str(HUB / "registry.json"), "--hub-base", str(HUB), "--out", str(out)])
    assert status == 0
    floor = json.loads(out.read_text())
    assert {s["name"] for s in floor["sources"]} == {"mini", "/meta/"}


def test_cli_fails_and_writes_nothing_when_a_vocabulary_fails(tmp_path, capsys):
    bad = tmp_path / "sources.yaml"
    bad.write_text(f"vocabularies:\n  - name: gone\n    namespace: 'http://x/#'\n    url: {tmp_path / 'nope.ttl'}\n"
                   "    format: turtle\n")
    out = tmp_path / "floor-labels.json"
    status = main(["floor-labels", "--sources", str(bad), "--registry", str(HUB / "registry.json"),
                   "--hub-base", str(HUB), "--out", str(out)])
    assert status == 1 and not out.exists()
    assert "gone" in capsys.readouterr().err


def test_the_shipped_list_has_twelve_vocabularies():
    vocabs = load_floor_sources()
    assert len(vocabs) == 12
    assert all(v["url"].startswith("https://") or v["url"].startswith("http://") for v in vocabs)
    assert {"schema", "prov", "org", "qudt", "dcterms", "time", "sioc", "foaf", "skos", "geo", "dcat",
            "odrl"} == {v["name"] for v in vocabs}
