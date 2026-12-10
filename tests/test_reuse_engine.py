"""Unit tests for the deep-search engine and the discover command's input handling."""
import json
from pathlib import Path

import pytest

from ontology_tooling.cli import main
from ontology_tooling.reuse.engine import _merge_sources, discover, read_concepts, read_log, slugify
from ontology_tooling.reuse.sources import SourceResult, Source


class Fixed(Source):
    def __init__(self, name, cands=(), error=None):
        self.name, self.cands, self.error = name, list(cands), error

    def search(self, labels):
        return SourceResult(self.name, list(self.cands), list(labels), self.error)


def cand(iri, label, kind="owl:Class", source="lov"):
    return {"source": source, "iri": iri, "label": label, "kind": kind, "definition": ""}


def test_slugify():
    assert slugify("Holarchy – Nested Wholes") == "holarchy-nested-wholes"
    assert slugify("!!!") == "topic"


def test_first_ontology_match_is_proposed_and_later_ones_are_not():
    a = Fixed("ontology-hub", [cand("http://x/A#Org", "Org")])
    b = Fixed("lov", [cand("http://y/Org", "y:Org")])
    report = discover("t", [{"label": "org"}], [a, b], today="2026-12-10", tool_version="0")
    term = report["terms"][0]
    assert term["outcome"] == "extend" and term["matched_iri"] == "http://x/A#Org"
    assert [c["accepted"] for c in term["candidates"]] == [True, False]


def test_a_match_past_the_top_n_is_still_kept():
    noise = [cand(f"http://n/{i}", f"other {i}") for i in range(6)]
    src = Fixed("lov", [*noise, cand("http://y/Org", "Org")])
    term = discover("t", [{"label": "org"}], [src], today="d", tool_version="0", top=5)["terms"][0]
    assert term["matched_iri"] == "http://y/Org"


def test_an_alt_label_can_match():
    src = Fixed("lov", [cand("http://y/Group", "Group")])
    term = discover("t", [{"label": "team", "alt_labels": ["group"]}], [src], today="d", tool_version="0")["terms"][0]
    assert term["outcome"] == "extend"


def test_a_failed_source_is_recorded_not_run():
    report = discover("t", [{"label": "x"}], [Fixed("lov", error="TimeoutError: slow")], today="d", tool_version="0")
    lov = next(s for s in report["sources"] if s["name"] == "lov")
    assert lov == {"name": "lov", "ran": False, "reason": "TimeoutError: slow"}


def test_merge_keeps_a_not_run_source_not_run():
    old = [{"name": "lov", "ran": False, "reason": "down"}]
    assert _merge_sources(old, [{"name": "lov", "ran": True}])[0]["ran"] is False
    assert _merge_sources([{"name": "lov", "ran": True}], old)[0]["ran"] is False


def test_read_concepts_csv_and_yaml(tmp_path):
    csv_file = tmp_path / "c.csv"
    csv_file.write_text("label,alt_labels,definition\nHolon,whole-part; part,A whole that is a part\n,,\n")
    assert read_concepts(csv_file) == [{"label": "Holon", "alt_labels": ["whole-part", "part"],
                                        "definition": "A whole that is a part"}]
    yml = tmp_path / "c.yaml"
    yml.write_text("concepts:\n  - Panarchy\n  - label: Holon\n    alt_labels: [part]\n")
    assert [c["label"] for c in read_concepts(yml)] == ["Panarchy", "Holon"]


def test_read_log_accepts_lists_rows_and_lines(tmp_path):
    a = tmp_path / "a.yaml"
    a.write_text("- label: panarchy\n- holon\n")
    b = tmp_path / "b.txt"
    b.write_text("panarchy\n\nholon: a whole\n")
    assert read_log(a) == ["panarchy", "holon"]
    assert read_log(b) == ["panarchy", "holon: a whole"]


@pytest.mark.parametrize("args", [["discover", "--topic", "t"], ["discover", "--concept", "x"]])
def test_discover_usage_errors(args, tmp_path, capsys):
    assert main([*args, "--out", str(tmp_path / "r.yaml")]) == 2


def test_discover_needs_no_ontology(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no ontology/*.ttl here
    fixtures = Path(__file__).parent / "fixtures" / "reuse"
    empty = {n: json.loads((fixtures / n / "empty.json").read_text()) for n in ("lov", "wikidata")}
    monkeypatch.setattr("ontology_tooling.reuse.sources.fetch_json",
                        lambda url, timeout=None: empty["lov" if "lov" in url else "wikidata"])
    status = main(["discover", "--topic", "t", "--concept", "zzzq", "--hub-index", str(fixtures / "index.json"),
                   "--floor-labels", str(fixtures / "floor-labels.json")])
    assert (tmp_path / "docs" / "reuse" / "t.reuse.yaml").exists()
    assert status == 0


def test_unreadable_hub_index_means_not_run(tmp_path, monkeypatch):
    monkeypatch.setattr("ontology_tooling.reuse.sources.fetch_json", lambda url, timeout=None: {})
    fixtures = Path(__file__).parent / "fixtures" / "reuse"
    out = tmp_path / "r.yaml"
    status = main(["discover", "--topic", "t", "--concept", "x", "--out", str(out),
                   "--hub-index", str(tmp_path / "missing.json"), "--floor-labels", str(fixtures / "floor-labels.json")])
    assert status == 1
    assert "ontology-hub" in out.read_text()


def _report_with(sources, label="holon"):
    return {"topic": "t", "slug": "t", "searched_at": "d", "tool_version": "0", "sources": sources,
            "terms": [{"label": label}], "logged_terms_covered": []}


def test_append_of_only_known_labels_searches_nothing_and_keeps_the_old_sources():
    old = _report_with([{"name": "ontology-hub", "ran": True}, {"name": "floor-labels", "ran": True}])
    down = [Fixed("lov", error="HTTPError 404"), Fixed("wikidata", error="HTTPError 404")]
    report = discover(None, [{"label": "Holon"}], down, today="d", tool_version="0", existing=old)
    assert report["sources"] == old["sources"]


def test_merge_marks_a_source_missing_from_the_old_report_not_run():
    merged = _merge_sources([{"name": "ontology-hub", "ran": True}],
                            [{"name": "ontology-hub", "ran": True}, {"name": "lov", "ran": True}])
    lov = next(s for s in merged if s["name"] == "lov")
    assert lov["ran"] is False and lov["reason"]


def test_blank_yaml_labels_are_dropped(tmp_path):
    yml = tmp_path / "c.yaml"
    yml.write_text("- label: ''\n- '   '\n- Holon\n")
    assert [c["label"] for c in read_concepts(yml)] == ["Holon"]


def test_a_blank_concept_flag_is_a_usage_error(tmp_path):
    assert main(["discover", "--topic", "t", "--concept", "  ", "--out", str(tmp_path / "r.yaml")]) == 2


def _offline(monkeypatch, failing=()):
    fixtures = Path(__file__).parent / "fixtures" / "reuse"
    empty = {n: json.loads((fixtures / n / "empty.json").read_text()) for n in ("lov", "wikidata")}

    def fetch(url, timeout=None):
        name = "lov" if "lov" in url else "wikidata"
        if name in failing:
            raise OSError("down")
        return empty[name]
    monkeypatch.setattr("ontology_tooling.reuse.sources.fetch_json", fetch)
    return ["--hub-index", str(fixtures / "index.json"), "--floor-labels", str(fixtures / "floor-labels.json")]


def test_append_refuses_to_write_when_a_source_fails(tmp_path, monkeypatch, capsys):
    out = tmp_path / "r.yaml"
    assert main(["discover", "--topic", "t", "--concept", "zzzq", "--out", str(out), *_offline(monkeypatch)]) == 0
    before = out.read_text()
    status = main(["discover", "--append", str(out), "--concept", "zzzr", *_offline(monkeypatch, failing=("lov",))])
    assert status == 1
    assert out.read_text() == before
    assert "lov" in capsys.readouterr().err
