"""One label normalizer for every place that compares labels.

NFKC, lowercase, trimmed; runs of whitespace and dashes become one space. The
lookup server ports this function and runs the same cases from
``tests/fixtures/reuse/normalize-cases.json``, so a label matches the same way
in a deep search and at run time.
"""
from __future__ import annotations

import re
import unicodedata
from functools import cache


@cache
def _separators() -> re.Pattern:
    dashes = "".join(chr(c) for c in range(0x110000) if unicodedata.category(chr(c)) == "Pd")
    return re.compile(r"[\s" + re.escape(dashes) + r"]+")


def normalize_label(label: str) -> str:
    """Return the comparison form of ``label``."""
    text = unicodedata.normalize("NFKC", label).lower()
    return _separators().sub(" ", text).strip()


def local_name(iri: str) -> str:
    """The last segment of an IRI, after its final ``#`` or ``/``."""
    return re.split(r"[#/]", iri.rstrip("#/"))[-1]
