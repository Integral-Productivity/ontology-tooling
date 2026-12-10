"""One label normalizer for every place that compares labels.

NFKC, lowercase, trimmed; runs of whitespace and dashes become one space. The
lookup server ports this function and runs the same cases from
``tests/fixtures/reuse/normalize-cases.json``, so a label matches the same way
in a deep search and at run time.
"""
from __future__ import annotations

import re
import unicodedata

_DASHES = "".join(chr(c) for c in range(0x110000) if unicodedata.category(chr(c)) == "Pd")
_SEPARATORS = re.compile(r"[\s" + re.escape(_DASHES) + r"]+")


def normalize_label(label: str) -> str:
    """Return the comparison form of ``label``."""
    text = unicodedata.normalize("NFKC", label).lower()
    return _SEPARATORS.sub(" ", text).strip()
