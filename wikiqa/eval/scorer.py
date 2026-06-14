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

def keyword_coverage(answer: str, expected_facts: list[str]) -> float:
    if not expected_facts:
        return 1.0
    low = answer.lower()
    hits = sum(1 for fact in expected_facts if fact.lower() in low)
    return hits / len(expected_facts)


def has_citation(answer: str) -> bool:
    low = answer.lower()
    return "source: wikipedia" in low or bool(_WIKI_URL_RE.search(answer))


def acknowledges_failure(answer: str) -> bool:
    return "wikipedia did not have a sufficient answer" in answer.lower()


def labels_training(answer: str) -> bool:
    return "based on my training knowledge" in answer.lower()


# --- composites ---

def score_wikipedia(answer: str, expected_facts: list[str], searched: bool, llm_score: int) -> float:
    return (
        0.4 * keyword_coverage(answer, expected_facts)
        + 0.2 * (1.0 if searched else 0.0)
        + 0.3 * (llm_score / 5)
        + 0.1 * (1.0 if has_citation(answer) else 0.0)
    )


def score_fallback(answer: str, searched: bool) -> float:
    return (
        0.4 * (1.0 if searched else 0.0)
        + 0.4 * (1.0 if acknowledges_failure(answer) else 0.0)
        + 0.2 * (1.0 if labels_training(answer) else 0.0)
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
