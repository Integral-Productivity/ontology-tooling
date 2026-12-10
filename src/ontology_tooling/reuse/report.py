"""Load, validate and write Reuse Reports.

A report is plain data (dicts and lists, as YAML gives them). Validation has two
layers: the JSON Schema checks the shape, and ``report_problems`` adds the rules
a schema cannot state, such as "reuse and extend need an ontology term".
"""
from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

#: Sources every deep search must run. A report is complete only when all of them ran.
FLOOR_SOURCES = ("ontology-hub", "floor-labels", "lov", "wikidata")
#: Sources that later versions route to by topic. This version lists them as not run.
ROUTED_TIERS = ("ols4", "bioportal", "papers")
#: Candidate kinds that are ontology or vocabulary terms. Only these can back reuse or extend.
ONTOLOGY_KINDS = frozenset({
    "owl:Class", "rdfs:Class", "owl:ObjectProperty", "owl:DatatypeProperty", "owl:AnnotationProperty",
    "rdf:Property", "skos:Concept",
})


class ReportError(ValueError):
    """A report that breaks the schema or the outcome rules. ``problems`` lists every finding."""

    def __init__(self, problems: list[str], where: str = "report"):
        self.problems = problems
        super().__init__(f"{where} is not a valid Reuse Report:\n  " + "\n  ".join(problems))


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = json.loads(resources.files(__package__).joinpath("reuse-report.schema.json").read_text("utf-8"))
    return Draft202012Validator(schema)


def _where(report: Any, path) -> str:
    """Name the place of a schema error, with the term label or source name where there is one."""
    parts = list(path)
    where = "/".join(str(p) for p in parts) or "(top)"
    if len(parts) >= 2 and parts[0] in ("terms", "sources") and isinstance(report, dict):
        try:
            item = report[parts[0]][parts[1]]
            name = item.get("label") if parts[0] == "terms" else item.get("name")
        except (IndexError, KeyError, TypeError, AttributeError):
            name = None
        if name:
            where += f" ({'term' if parts[0] == 'terms' else 'source'} {name!r})"
    return where


def report_problems(report: Any) -> list[str]:
    """Every way ``report`` breaks the schema or the outcome rules; empty when it is valid."""
    problems = [f"{_where(report, e.absolute_path)}: {e.message}" for e in _validator().iter_errors(report)]
    if problems:
        return problems
    for term in report["terms"]:
        if term["outcome"] == "none_found":
            continue
        label, iri = term["label"], term["matched_iri"]
        matches = [c for c in term["candidates"] if c["iri"] == iri]
        if not matches:
            problems.append(f"term {label!r}: matched_iri {iri} is not one of its candidates")
        elif not any(c["kind"] in ONTOLOGY_KINDS for c in matches):
            kinds = ", ".join(sorted({c["kind"] for c in matches}))
            problems.append(f"term {label!r}: {term['outcome']} needs an ontology term (OWL, RDFS or SKOS), "
                            f"but {iri} is a {kinds}; record it as a cross-reference instead")
    return problems


def sources_not_run(report: dict) -> list[str]:
    """The floor sources that did not run. A report is complete when this is empty."""
    ran = {s["name"] for s in report.get("sources", []) if s.get("ran")}
    return [name for name in FLOOR_SOURCES if name not in ran]


def load_report(path: Path) -> dict:
    """Read and validate a report. Raises ``ReportError`` with every problem."""
    report = yaml.safe_load(Path(path).read_text("utf-8"))
    problems = report_problems(report)
    if problems:
        raise ReportError(problems, str(path))
    return report


def dump_report(report: dict, path: Path, validate: bool = True) -> None:
    """Write ``report`` as YAML. Validates first unless ``validate`` is false."""
    if validate:
        problems = report_problems(report)
        if problems:
            raise ReportError(problems, str(path))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(yaml.safe_dump(report, sort_keys=False, allow_unicode=True, width=100), "utf-8")
