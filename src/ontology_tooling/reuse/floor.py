"""Build the floor label list (``floor-labels.json``) from published RDF files.

The list holds the classes, properties and SKOS concepts of the floor
vocabularies (``floor-sources.yaml``) and of every hub-registered ontology whose
Turtle file is public. Terms of a ``listed: false`` prefix are left out until
that ontology is public. A vocabulary that cannot be downloaded, or that yields
no terms, is a problem: the caller must not publish a list that silently lost a
source.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.request import Request, urlopen

import rdflib
import yaml
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS

from .normalize import normalize_label
from .sources.base import TIMEOUT, USER_AGENT

SHIPPED_SOURCES = Path(__file__).with_name("floor-sources.yaml")
ACCEPT = "text/turtle, application/rdf+xml;q=0.9, */*;q=0.1"
DEFINITION_LIMIT = 300

#: Kinds in priority order: a subject typed as several keeps the first one listed.
KINDS = [(OWL.Class, "owl:Class"), (OWL.ObjectProperty, "owl:ObjectProperty"),
         (OWL.DatatypeProperty, "owl:DatatypeProperty"), (OWL.AnnotationProperty, "owl:AnnotationProperty"),
         (RDFS.Class, "rdfs:Class"), (RDF.Property, "rdf:Property"), (SKOS.Concept, "skos:Concept")]
#: Namespaces of the modeling languages themselves; a hub file that declares them is not defining them.
LANGUAGE_NAMESPACES = (str(OWL), str(RDF), str(RDFS), str(SKOS), "http://www.w3.org/2001/XMLSchema#")


def load_floor_sources(path: Path | None = None) -> list[dict]:
    """The vocabularies to build from. Relative local paths are read against the list file's folder."""
    path = Path(path) if path else SHIPPED_SOURCES
    vocabs = yaml.safe_load(path.read_text("utf-8"))["vocabularies"]
    for v in vocabs:
        if not v["url"].startswith(("http://", "https://")) and not Path(v["url"]).is_absolute():
            v["url"] = str(path.parent / v["url"])
    return vocabs


def fetch_bytes(location: str) -> bytes:
    """GET an http(s) URL with a generic client name, or read a local file."""
    if location.startswith(("http://", "https://")):
        req = Request(location, headers={"User-Agent": USER_AGENT, "Accept": ACCEPT})
        with urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310 (URLs come from the shipped list or the caller)
            return resp.read()
    return Path(location).read_bytes()


def _texts(graph: rdflib.Graph, subject, predicate) -> list[str]:
    """Literal values, English or untagged first, each once."""
    values = [o for o in graph.objects(subject, predicate) if isinstance(o, rdflib.Literal)]
    values.sort(key=lambda o: (o.language not in (None, "en"), str(o)))
    return list(dict.fromkeys(str(o).strip() for o in values if str(o).strip()))


def _local_name(iri: str) -> str:
    return re.split(r"[#/]", iri.rstrip("#/"))[-1]


def extract_terms(graph: rdflib.Graph, vocabulary: str, *, namespace: str | None = None, hub: bool = False,
                  exclude: tuple[str, ...] = ()) -> list[dict]:
    """One entry per class, property or SKOS concept, with its labels, alternative labels and a short definition."""
    found: dict[str, str] = {}
    for rdf_type, kind in KINDS:
        for subject in graph.subjects(RDF.type, rdf_type):
            iri = str(subject)
            if not isinstance(subject, rdflib.URIRef) or iri in found:
                continue
            if (namespace and not iri.startswith(namespace)) or iri.startswith(exclude):
                continue
            found[iri] = kind
    terms = []
    for iri in sorted(found):
        s = rdflib.URIRef(iri)
        labels = list(dict.fromkeys(_texts(graph, s, RDFS.label) + _texts(graph, s, SKOS.prefLabel))) or [
            _local_name(iri)]
        alt = [a for a in _texts(graph, s, SKOS.altLabel) if a not in labels]
        definition = next(iter(_texts(graph, s, SKOS.definition) + _texts(graph, s, RDFS.comment)
                               + _texts(graph, s, DCTERMS.description)), "")
        terms.append({"iri": iri, "vocabulary": vocabulary, "hub": hub, "kind": found[iri], "labels": labels,
                      "alt_labels": alt,
                      "normalized": list(dict.fromkeys(n for n in map(normalize_label, labels + alt) if n)),
                      "definition": definition[:DEFINITION_LIMIT]})
    return terms


def _parse(location: str, fmt: str | None) -> rdflib.Graph:
    return rdflib.Graph().parse(data=fetch_bytes(location), format=fmt or "turtle")


def build_floor(vocabularies: list[dict], registry: dict, hub_base: str, *, today: str) -> tuple[dict, list[str]]:
    """Return the label list and its problems (a failed download, a zero term count)."""
    sources, terms, problems = [], [], []
    vocab_namespaces = tuple(v["namespace"] for v in vocabularies)

    def add(name, kind, url, extracted):
        if not extracted:
            problems.append(f"{name}: no terms found")
        sources.append({"name": name, "kind": kind, "url": url, "fetched_at": today, "term_count": len(extracted)})
        terms.extend(extracted)

    for v in vocabularies:
        try:
            graph = _parse(v["url"], v.get("format"))
        except Exception as err:  # noqa: BLE001 (any failure means this vocabulary is missing)
            problems.append(f"{v['name']}: could not download {v['url']}: {type(err).__name__}: {err}")
            continue
        add(v["name"], "vocabulary", v["url"], extract_terms(graph, v["name"], namespace=v["namespace"]))
    for prefix, entry in registry.get("prefixes", {}).items():
        if entry.get("listed") is False or not entry.get("turtle"):
            continue  # withheld until the ontology is public
        url = hub_base.rstrip("/") + entry["turtle"]
        try:
            graph = _parse(url, "turtle")
        except Exception as err:  # noqa: BLE001
            problems.append(f"{prefix}: could not download {url}: {type(err).__name__}: {err}")
            continue
        add(prefix, "hub", url, extract_terms(graph, prefix, hub=True,
                                              exclude=vocab_namespaces + LANGUAGE_NAMESPACES))
    return {"generated_at": today, "sources": sources, "terms": terms}, problems
