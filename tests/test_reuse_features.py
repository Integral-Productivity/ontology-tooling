"""Step definitions for features/reuse_report.feature, driven through the CLI."""
import json
from pathlib import Path

import pytest
import yaml
from pytest_bdd import given, parsers, scenarios, then, when

from ontology_tooling.cli import main
from ontology_tooling.reuse import dump_report

FIXTURES = Path(__file__).parent / "fixtures" / "reuse"
scenarios("features/reuse_report.feature")

RECORDED = {"lov": {"organization": "organization.json"}, "wikidata": {"holon": "holon.json"}}


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    state = {"tmp": tmp_path, "failing": set(), "log": None}

    def fetch(url, timeout=None):
        folder = "lov" if "lov" in url else "wikidata"
        if folder in state["failing"]:
            raise TimeoutError("timed out")
        for text, name in RECORDED[folder].items():
            if f"={text}&" in url:
                return json.loads((FIXTURES / folder / name).read_text())
        return json.loads((FIXTURES / folder / "empty.json").read_text())

    monkeypatch.setattr("ontology_tooling.reuse.sources.fetch_json", fetch)
    return state


def run(ctx, args):
    ctx["out"] = ctx.get("out") or ctx["tmp"] / "report.reuse.yaml"
    base = ["discover", "--hub-index", str(FIXTURES / "index.json"),
            "--floor-labels", str(FIXTURES / "floor-labels.json")]
    ctx["status"] = main(base + args)
    ctx["report"] = yaml.safe_load(ctx["out"].read_text())


def term(ctx, label):
    return next(t for t in ctx["report"]["terms"] if t["label"] == label)


@given("the floor sources answer from recorded fixtures")
def recorded_sources(ctx):
    pass


@given("LOV does not answer")
def lov_down(ctx):
    ctx["failing"].add("lov")


@given(parsers.parse('the unsearched log holds "{a}" and "{b}"'))
def unsearched_log(ctx, a, b):
    ctx["log"] = ctx["tmp"] / "log.yaml"
    ctx["log"].write_text(yaml.safe_dump([a, b]))


@given(parsers.parse('an existing report for topic "{topic}" searched on "{date}" with term "{label}"'))
def existing_report(ctx, topic, date, label):
    ctx["out"] = ctx["tmp"] / "existing.reuse.yaml"
    sources = [{"name": n, "ran": True} for n in ("ontology-hub", "floor-labels", "lov", "wikidata")]
    sources += [{"name": n, "ran": False, "reason": "not in v1"} for n in ("ols4", "bioportal", "papers")]
    dump_report({"topic": topic, "slug": topic, "searched_at": date, "tool_version": "0.4.0", "sources": sources,
                 "terms": [{"label": label, "alt_labels": [], "searched_at": date, "outcome": "none_found",
                            "queries": {}, "candidates": [], "cross_references": []}],
                 "logged_terms_covered": []}, ctx["out"])


@when(parsers.re(r'I run discover on topic "(?P<topic>[^"]+)" with concepts (?P<labels>.+?)(?P<log> and the log)?$'))
def run_discover(ctx, topic, labels, log):
    args = ["--topic", topic, "--out", str(ctx["tmp"] / "report.reuse.yaml")]
    for label in [p.strip().strip('"') for p in labels.split(" and ")]:
        args += ["--concept", label]
    if log:
        args += ["--covered-log", str(ctx["log"])]
    run(ctx, args)


@when(parsers.parse('I append the concept "{label}" to that report'))
def append(ctx, label):
    run(ctx, ["--append", str(ctx["out"]), "--concept", label])


@then(parsers.parse("the command exits with status {status:d}"))
def exits(ctx, status):
    assert ctx["status"] == status


@then(parsers.parse('every term in the report has outcome "{outcome}"'))
def every_outcome(ctx, outcome):
    assert ctx["report"]["terms"] and {t["outcome"] for t in ctx["report"]["terms"]} == {outcome}


@then(parsers.parse('the term "{label}" has outcome "{outcome}" with matched IRI "{iri}"'))
def outcome_with_iri(ctx, label, outcome, iri):
    t = term(ctx, label)
    assert (t["outcome"], t["matched_iri"]) == (outcome, iri)


@then(parsers.parse('the term "{label}" has outcome "{outcome}"'))
def outcome_only(ctx, label, outcome):
    assert term(ctx, label)["outcome"] == outcome


@then(parsers.parse('the term "{label}" has a Wikidata cross-reference "{qid}"'))
def cross_ref(ctx, label, qid):
    assert qid in [x["id"] for x in term(ctx, label)["cross_references"] if x["source"] == "wikidata"]


@then(parsers.parse('the report lists "{a}", "{b}" and "{c}" as not run with reason "{reason}"'))
def routed_not_run(ctx, a, b, c, reason):
    sources = {s["name"]: s for s in ctx["report"]["sources"]}
    for name in (a, b, c):
        assert sources[name]["ran"] is False and sources[name]["reason"] == reason


@then(parsers.parse('the report lists "{name}" as not run'))
def not_run(ctx, name):
    assert next(s for s in ctx["report"]["sources"] if s["name"] == name)["ran"] is False


@then(parsers.parse('the report has the terms "{a}" and "{b}"'))
def has_terms(ctx, a, b):
    assert [t["label"] for t in ctx["report"]["terms"]] == [a, b]


@then(parsers.parse('the term "{label}" still has searched date "{date}"'))
def term_date(ctx, label, date):
    assert term(ctx, label)["searched_at"] == date


@then(parsers.parse('the report still has searched date "{date}"'))
def report_date(ctx, date):
    assert ctx["report"]["searched_at"] == date


@then(parsers.parse('the report lists "{label}" as a covered logged term'))
def covered(ctx, label):
    assert label in ctx["report"]["logged_terms_covered"]


@then(parsers.parse('the report does not list "{label}" as a covered logged term'))
def not_covered(ctx, label):
    assert label not in ctx["report"]["logged_terms_covered"]
