"""Shared citation detection used by both the REPL display and the eval scorer."""
from __future__ import annotations

import re

_WIKI_URL_RE = re.compile(r"en\.wikipedia\.org/wiki/", re.IGNORECASE)


def has_citation(answer: str) -> bool:
    """True if the answer cites Wikipedia (a 'Source: Wikipedia' note or a wiki URL)."""
    low = answer.lower()
    return "source: wikipedia" in low or bool(_WIKI_URL_RE.search(answer))
