"""The reuse subcommands of the ``ontology-tooling`` command line.

  ontology-tooling discover --topic T (--concept L ... | --concepts FILE) [--out FILE] [--covered-log FILE]
  ontology-tooling discover --append REPORT --concept L ...
  ontology-tooling floor-labels [--out reuse/floor-labels.json] [--registry registry.json]
  ontology-tooling reuse-index-entry REPORT --report-url URL [--prefix /name/] [--index reuse/index.json]

``discover`` writes a Reuse Report and exits 1 when a floor source did not run,
naming it, because an incomplete search cannot gate a modeling decision.
"""
from __future__ import annotations

import argparse
import json
import datetime as dt
import sys
from pathlib import Path

from .. import __version__
from . import sources as reuse_sources
from .floor import build_floor, load_floor_sources
from .index import index_entries, merge_index
from .engine import discover, read_concepts, read_log, slugify
from .report import ReportError, dump_report, load_report, sources_not_run
from .sources import FloorLabelsSource, HubIndexSource, LovSource, Source, SourceResult, WikidataSource

HUB = "https://ontology.integralproductivity.com"
DEFAULT_HUB_INDEX = f"{HUB}/reuse/index.json"
DEFAULT_FLOOR_LABELS = f"{HUB}/reuse/floor-labels.json"
DEFAULT_REGISTRY = "https://raw.githubusercontent.com/Integral-Productivity/ontology-hub/main/registry.json"


class UnreadableSource(Source):
    """A floor source whose data could not be loaded: it reports the error for every concept."""

    def __init__(self, name: str, error: str):
        self.name, self.error = name, error

    def search(self, labels):
        return SourceResult(self.name, [], [], self.error)


def add_parsers(sub: argparse._SubParsersAction) -> None:
    d = sub.add_parser("discover", help="search the floor sources for existing terms and write a Reuse Report")
    d.add_argument("--topic", help="what the concepts are about (names the report)")
    d.add_argument("--concept", action="append", default=[], help="a concept label (repeat for more)")
    d.add_argument("--concepts", type=Path, help="YAML or CSV file of concepts")
    d.add_argument("--out", type=Path, help="report path (default docs/reuse/<slug>.reuse.yaml, or the --append file)")
    d.add_argument("--append", type=Path, help="add the concepts to this existing report")
    d.add_argument("--covered-log", type=Path, help="open unsearched-log labels to mark as covered")
    d.add_argument("--hub-index", default=DEFAULT_HUB_INDEX, help="path or URL of the hub's reuse index")
    d.add_argument("--floor-labels", default=DEFAULT_FLOOR_LABELS, help="path or URL of the floor label list")
    d.add_argument("--lov-url", default=None, help="LOV term search endpoint")
    d.add_argument("--wikidata-url", default=None, help="Wikidata API endpoint")
    f = sub.add_parser("floor-labels", help="build the floor label list from the vocabularies and public hub ontologies")
    f.add_argument("--out", type=Path, default=Path("reuse/floor-labels.json"))
    f.add_argument("--registry", default=DEFAULT_REGISTRY, help="path or URL of the hub's registry.json")
    f.add_argument("--hub-base", default=HUB, help="where the hub serves each ontology's Turtle file")
    f.add_argument("--sources", type=Path, help="vocabulary list (default: the 12 shipped floor vocabularies)")
    i = sub.add_parser("reuse-index-entry", help="add a Reuse Report's terms to the hub index")
    i.add_argument("report", type=Path)
    i.add_argument("--report-url", required=True, help="where the report is published (the entries link to it)")
    i.add_argument("--prefix", help="the hub prefix of the ontology the report belongs to, e.g. /metawork/")
    i.add_argument("--index", type=Path, default=Path("reuse/index.json"))
    i.add_argument("--registry", default=DEFAULT_REGISTRY, help="path or URL of the hub's registry.json")


def _load(name: str, location: str):
    try:
        return reuse_sources.read_json(location, reuse_sources.fetch_json), None
    except Exception as err:  # noqa: BLE001 (any failure means this source cannot run)
        return None, UnreadableSource(name, f"could not read {location}: {type(err).__name__}: {err}")


def _late_bound_fetch(url: str, timeout: float | None = None):
    return reuse_sources.fetch_json(url, timeout=timeout)


def _endpoint(url: str | None) -> dict:
    return {"fetch": _late_bound_fetch, **({"base_url": url} if url else {})}


def _sources(a: argparse.Namespace) -> list[Source]:
    floor, floor_err = _load(FloorLabelsSource.name, a.floor_labels)
    index, index_err = _load(HubIndexSource.name, a.hub_index)
    return [index_err or HubIndexSource(index, floor),
            floor_err or FloorLabelsSource(floor),
            LovSource(**_endpoint(a.lov_url)), WikidataSource(**_endpoint(a.wikidata_url))]


def run_discover(a: argparse.Namespace) -> int:
    concepts = [{"label": c.strip(), "alt_labels": []} for c in a.concept if c.strip()]
    if a.concepts:
        concepts += read_concepts(a.concepts)
    if not concepts:
        print("discover needs at least one --concept or a --concepts file", file=sys.stderr)
        return 2
    existing = None
    if a.append:
        try:
            existing = load_report(a.append)
        except ReportError as err:
            print(f"cannot append: {err}", file=sys.stderr)
            return 1
    elif not a.topic:
        print("discover needs --topic (or --append REPORT)", file=sys.stderr)
        return 2
    log = read_log(a.covered_log) if a.covered_log else []
    report = discover(a.topic, concepts, _sources(a), today=dt.date.today().isoformat(),
                      tool_version=__version__, open_log=log, existing=existing)
    missing = sources_not_run(report)
    if existing is not None:
        newly_missing = [name for name in missing if name not in sources_not_run(existing)]
        if newly_missing:
            # Writing would mark sources not run for terms they already covered, and a later
            # --append could not clear that, so keep the old report as it is.
            print("not appended; these floor sources did not run: " + ", ".join(newly_missing), file=sys.stderr)
            return 1
    out = a.out or a.append or Path("docs/reuse") / f"{slugify(a.topic)}.reuse.yaml"
    dump_report(report, out)
    found = sum(t["outcome"] != "none_found" for t in report["terms"])
    print(f"wrote {out}: {len(report['terms'])} terms, {found} with a reuse or extend candidate")
    if missing:
        print("incomplete search; these floor sources did not run: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


def run_floor_labels(a: argparse.Namespace) -> int:
    try:
        registry = reuse_sources.read_json(a.registry, reuse_sources.fetch_json)
    except Exception as err:  # noqa: BLE001
        print(f"could not read the registry {a.registry}: {type(err).__name__}: {err}", file=sys.stderr)
        return 1
    floor, problems = build_floor(load_floor_sources(a.sources), registry, a.hub_base,
                                  today=dt.date.today().isoformat())
    for msg in problems:
        print(msg, file=sys.stderr)
    if problems:
        print(f"{a.out} not written: fix the sources above first", file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(floor, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = ", ".join(f"{s['name']} {s['term_count']}" for s in floor["sources"])
    print(f"wrote {a.out}: {len(floor['terms'])} terms ({counts})")
    return 0


def run_index_entry(a: argparse.Namespace) -> int:
    try:
        report = load_report(a.report)
    except ReportError as err:
        print(f"no entries written: {err}", file=sys.stderr)
        return 1
    missing = sources_not_run(report)
    if missing:
        print(f"no entries written: incomplete search, these floor sources did not run: {', '.join(missing)}",
              file=sys.stderr)
        return 1
    if a.prefix:
        try:
            registry = reuse_sources.read_json(a.registry, reuse_sources.fetch_json)
        except Exception as err:  # noqa: BLE001
            print(f"could not read the registry {a.registry}: {type(err).__name__}: {err}", file=sys.stderr)
            return 1
        entry = registry.get("prefixes", {}).get(a.prefix)
        if entry is None:
            print(f"{a.prefix} is not a registered hub prefix", file=sys.stderr)
            return 1
        if entry.get("listed") is False:
            print(f"entries for {a.prefix} are withheld until the repository is public; "
                  "rerun this command once the prefix is listed")
            return 0
    entries = index_entries(report, report_url=a.report_url, prefix=a.prefix, listed=True)
    try:
        index = json.loads(a.index.read_text("utf-8"))
    except FileNotFoundError:
        index = {"entries": []}
    a.index.parent.mkdir(parents=True, exist_ok=True)
    a.index.write_text(json.dumps(merge_index(index, entries), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(entries)} entries to {a.index}")
    return 0
