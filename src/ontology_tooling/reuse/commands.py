"""The reuse subcommands of the ``ontology-tooling`` command line.

  ontology-tooling discover --topic T (--concept L ... | --concepts FILE) [--out FILE] [--covered-log FILE]
  ontology-tooling discover --append REPORT --concept L ...

``discover`` writes a Reuse Report and exits 1 when a floor source did not run,
naming it, because an incomplete search cannot gate a modeling decision.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from .. import __version__
from . import sources as reuse_sources
from .engine import discover, read_concepts, read_log, slugify
from .report import ReportError, dump_report, load_report, sources_not_run
from .sources import FloorLabelsSource, HubIndexSource, LovSource, Source, SourceResult, WikidataSource

HUB = "https://ontology.integralproductivity.com"
DEFAULT_HUB_INDEX = f"{HUB}/reuse/index.json"
DEFAULT_FLOOR_LABELS = f"{HUB}/reuse/floor-labels.json"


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


def _load(name: str, location: str):
    try:
        return reuse_sources.read_json(location, reuse_sources.fetch_json), None
    except Exception as err:  # noqa: BLE001 (any failure means this source cannot run)
        return None, UnreadableSource(name, f"could not read {location}: {type(err).__name__}: {err}")


def _sources(a: argparse.Namespace) -> list[Source]:
    # Look the fetch function up at call time, so a test can replace it.
    fetch = lambda url, timeout=None: reuse_sources.fetch_json(url, timeout=timeout)  # noqa: E731
    floor, floor_err = _load("floor-labels", a.floor_labels)
    index, index_err = _load("ontology-hub", a.hub_index)
    lov = LovSource(fetch=fetch) if a.lov_url is None else LovSource(base_url=a.lov_url, fetch=fetch)
    wd = WikidataSource(fetch=fetch) if a.wikidata_url is None else WikidataSource(base_url=a.wikidata_url, fetch=fetch)
    return [index_err or HubIndexSource(index, floor),
            floor_err or FloorLabelsSource(floor),
            lov, wd]


def run_discover(a: argparse.Namespace) -> int:
    concepts = [{"label": c, "alt_labels": []} for c in a.concept]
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
    out = a.out or a.append or Path("docs/reuse") / f"{slugify(a.topic)}.reuse.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    dump_report(report, out)
    missing = sources_not_run(report)
    found = sum(t["outcome"] != "none_found" for t in report["terms"])
    print(f"wrote {out}: {len(report['terms'])} terms, {found} with a reuse or extend candidate")
    if missing:
        print("incomplete search; these floor sources did not run: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0
