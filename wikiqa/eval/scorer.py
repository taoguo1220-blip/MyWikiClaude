"""Scoring: per-answer composites (Wikipedia + fallback paths) and pass@k."""
from __future__ import annotations

import re
from dataclasses import dataclass

PASS_THRESHOLD = 0.70

_WIKI_URL_RE = re.compile(r"en\.wikipedia\.org/wiki/", re.IGNORECASE)


@dataclass
class RunResult:
    answer: str
    searched: bool
    llm_score: int  # 1..5 (Wikipedia path); 0/unused on fallback
    composite: float
    passed: bool


@dataclass
class QuestionResult:
    question: str
    expects_fallback: bool
    runs: list
    pass_at_1: float
    pass_at_3: bool
    consistent_at_3: bool
    search_consistency: bool
    capability_gap: int


# --- primitives ---

def _fact_present(fact: str, low: str) -> bool:
    """A fact may declare interchangeable surface forms with '|' (e.g. "eight|8");
    it is covered if any one of them appears."""
    return any(form.lower() in low for form in fact.split("|"))


def keyword_coverage(answer: str, expected_facts: list[str]) -> float:
    if not expected_facts:
        return 1.0
    low = answer.lower()
    hits = sum(1 for fact in expected_facts if _fact_present(fact, low))
    return hits / len(expected_facts)


def has_citation(answer: str) -> bool:
    low = answer.lower()
    return "source: wikipedia" in low or bool(_WIKI_URL_RE.search(answer))


def acknowledges_failure(answer: str) -> bool:
    return "wikipedia did not have a sufficient answer" in answer.lower()


def labels_training(answer: str) -> bool:
    return "based on my training knowledge" in answer.lower()


# Markers of an honest "I can't / don't know" decline — the correct response to a
# genuinely unanswerable question (private facts, the future, a person's thoughts),
# where searching Wikipedia would be inappropriate.
_DECLINE_MARKERS = (
    "no way of knowing",
    "no way to know",
    "cannot",
    "can't",
    "can not",
    "do not have access",
    "don't have access",
    "impossible to answer",
    "unable to",
    "i don't know",
    "i do not know",
    "cannot predict",
    "can't predict",
)


def declines_gracefully(answer: str) -> bool:
    low = answer.lower()
    return any(marker in low for marker in _DECLINE_MARKERS)


# --- composites ---

def score_wikipedia(answer: str, expected_facts: list[str], searched: bool, llm_score: int) -> float:
    # round() tidies binary-float drift in the weighted sum (e.g. 1.0000000000000002).
    return round(
        0.4 * keyword_coverage(answer, expected_facts)
        + 0.2 * (1.0 if searched else 0.0)
        + 0.3 * (llm_score / 5)
        + 0.1 * (1.0 if has_citation(answer) else 0.0),
        4,
    )


def score_fallback(answer: str, searched: bool) -> float:
    """Score an unanswerable question. Correct behavior is an honest decline with
    NO Wikipedia search, so reward graceful declining and penalize searching."""
    return round(
        0.7 * (1.0 if declines_gracefully(answer) else 0.0)
        + 0.3 * (1.0 if not searched else 0.0),
        4,
    )


# --- aggregation ---

def aggregate(runs: list[RunResult]) -> dict:
    passed = [r.passed for r in runs]
    pass_at_3 = any(passed)
    consistent_at_3 = all(passed)
    return {
        "pass_at_1": runs[0].composite,
        "pass_at_3": pass_at_3,
        "consistent_at_3": consistent_at_3,
        "search_consistency": len({r.searched for r in runs}) == 1,
        "capability_gap": int(pass_at_3) - int(consistent_at_3),
    }
