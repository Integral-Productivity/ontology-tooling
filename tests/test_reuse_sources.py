"""Floor source adapters: each one returns candidates in the same record shape."""
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from ontology_tooling.reuse.sources import (FloorLabelsSource, HubIndexSource, LovSource, WikidataSource,
                                            fetch_json, read_json)

FIXTURES = Path(__file__).parent / "fixtures" / "reuse"
RECORD_KEYS = {"source", "iri", "label", "kind", "definition"}


def recorded(folder, mapping):
    """A fetch that answers from recorded files, keyed by the search text in the URL."""
    calls = []

    def fetch(url, timeout=None):
        calls.append(url)
        for text, name in mapping.items():
            if f"={text}&" in url or url.endswith(f"={text}"):
                return json.loads((FIXTURES / folder / name).read_text())
        return json.loads((FIXTURES / folder / "empty.json").read_text())
    fetch.calls = calls
    return fetch


def test_lov_maps_a_class_to_owl_class():
    result = LovSource(fetch=recorded("lov", {"organization": "organization.json"})).search(["organization"])
    assert result.error is None
    assert result.queries == ["organization"]
    by_iri = {c["iri"]: c for c in result.candidates}
    assert by_iri["http://www.w3.org/ns/org#Organization"]["kind"] == "owl:Class"
    assert by_iri["http://www.w3.org/ns/org#Organization"]["label"] == "org:Organization"
    assert by_iri["http://www.w3.org/ns/org#memberOf"]["kind"] == "rdf:Property"
    assert all(RECORD_KEYS <= set(c) and c["source"] == "lov" for c in result.candidates)


def test_wikidata_items_are_not_ontology_terms():
    result = WikidataSource(fetch=recorded("wikidata", {"holon": "holon.json"})).search(["holon"])
    assert result.error is None
    assert {c["kind"] for c in result.candidates} == {"wikidata-item"}
    first = result.candidates[0]
    assert first["iri"] == "http://www.wikidata.org/entity/Q192213"
    assert first["label"] == "Holon"
    assert first["definition"] == "city in the Tel Aviv District of Israel"


def test_floor_labels_find_a_term_by_label_and_by_alt_label():
    floor = read_json(str(FIXTURES / "floor-labels.json"))
    source = FloorLabelsSource(floor)
    for query in ("concept", "Idea"):
        iris = [c["iri"] for c in source.search([query]).candidates]
        assert iris == ["http://www.w3.org/2004/02/skos/core#Concept"], query
    assert source.search(["concept"]).candidates[0]["vocabulary"] == "skos"


def test_floor_labels_leave_hub_ontologies_to_the_hub_source():
    floor = read_json(str(FIXTURES / "floor-labels.json"))
    assert FloorLabelsSource(floor).search(["group"]).candidates == []
    hub = HubIndexSource(read_json(str(FIXTURES / "index.json")), floor).search(["group"])
    assert [c["iri"] for c in hub.candidates] == ["https://ontology.integralproductivity.com/metawork#Group"]


def test_hub_index_returns_earlier_reuse_and_extend_matches():
    hub = HubIndexSource(read_json(str(FIXTURES / "index.json")))
    result = hub.search(["decision"])
    assert [(c["iri"], c["kind"]) for c in result.candidates] == [("http://www.w3.org/ns/prov#Activity", "owl:Class")]
    assert hub.search(["panarchy"]).candidates == []


@pytest.mark.parametrize("failure", [TimeoutError("timed out"), HTTPError("u", 500, "Server Error", {}, None)])
def test_a_failing_source_gives_an_error_result_not_an_empty_list(failure):
    def fetch(url, timeout=None):
        raise failure
    result = LovSource(fetch=fetch).search(["organization"])
    assert result.error and result.candidates == []


def test_an_empty_answer_is_zero_candidates_and_no_error():
    result = LovSource(fetch=recorded("lov", {})).search(["zzzq"])
    assert result.error is None and result.candidates == []


def test_every_label_is_queried_and_duplicates_are_dropped():
    fetch = recorded("lov", {"organization": "organization.json"})
    result = LovSource(fetch=fetch).search(["organization", "Organization", "organisation"])
    assert result.queries == ["organization", "organisation"]
    assert len(fetch.calls) == 2
    assert len({c["iri"] for c in result.candidates}) == len(result.candidates)


@pytest.mark.live
def test_live_lov_and_wikidata_answer():
    assert LovSource().search(["organization"]).error is None
    assert WikidataSource().search(["holon"]).candidates


def test_read_json_reads_a_url_through_fetch():
    seen = []
    assert read_json("https://example.org/x.json", fetch=lambda u, timeout=None: seen.append(u) or {"a": 1}) == {"a": 1}
    assert seen == ["https://example.org/x.json"]
    assert callable(fetch_json)
