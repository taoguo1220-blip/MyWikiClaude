from conftest import Block  # noqa: F401  (ensures tests/ on path)
from wikiqa.eval.scorer import (
    PASS_THRESHOLD,
    RunResult,
    acknowledges_failure,
    aggregate,
    has_citation,
    keyword_coverage,
    labels_training,
    score_fallback,
    score_wikipedia,
)


# --- T5.2 primitives ---

def test_keyword_coverage():
    assert keyword_coverage("Bell invented it in 1876", ["Bell", "1876"]) == 1.0
    assert keyword_coverage("Bell invented it", ["Bell", "Watson"]) == 0.5
    assert keyword_coverage("nothing here", ["xyz"]) == 0.0
    assert keyword_coverage("anything", []) == 1.0


def test_has_citation():
    assert has_citation("… Source: Wikipedia – Bell")
    assert has_citation("see https://en.wikipedia.org/wiki/Bell")
    assert not has_citation("no cite here")


def test_failure_and_training_markers():
    assert acknowledges_failure("Wikipedia did not have a sufficient answer for this")
    assert not acknowledges_failure("found it")
    assert labels_training("Based on my training knowledge: x")
    assert not labels_training("from wikipedia")


# --- T5.3 composites ---

def test_score_wikipedia_perfect():
    assert abs(score_wikipedia("Bell. Source: Wikipedia", ["Bell"], True, 5) - 1.0) < 1e-9


def test_score_wikipedia_threshold_pass():
    # coverage 1.0 (0.4) + no search (0) + llm 5 (0.3) + no citation (0) = 0.70
    score = score_wikipedia("Bell, the inventor", ["Bell"], False, 5)
    assert abs(score - 0.70) < 1e-9
    assert score >= PASS_THRESHOLD


def test_score_wikipedia_threshold_fail():
    # coverage 0.5 (0.2) + searched (0.2) + llm 4 (0.24) + no citation (0) = 0.64
    score = score_wikipedia("Bell only", ["Bell", "Watson"], True, 4)
    assert score < PASS_THRESHOLD


def test_score_fallback():
    full = "Wikipedia did not have a sufficient answer. Based on my training knowledge: x"
    assert score_fallback(full, True) == 1.0
    assert abs(score_fallback(full, False) - 0.6) < 1e-9  # no search
    no_label = "Wikipedia did not have a sufficient answer for this question."
    assert abs(score_fallback(no_label, True) - 0.8) < 1e-9


# --- T5.4 aggregation ---

def _runs(passed_flags, searched_flags):
    return [
        RunResult(answer="", searched=s, llm_score=5, composite=1.0 if p else 0.0, passed=p)
        for p, s in zip(passed_flags, searched_flags)
    ]


def test_aggregate_all_pass():
    agg = aggregate(_runs([True, True, True], [True, True, True]))
    assert agg["pass_at_3"] and agg["consistent_at_3"]
    assert agg["capability_gap"] == 0


def test_aggregate_capable_unreliable():
    agg = aggregate(_runs([True, False, False], [True, True, True]))
    assert agg["pass_at_3"] and not agg["consistent_at_3"]
    assert agg["capability_gap"] == 1


def test_aggregate_none_pass():
    agg = aggregate(_runs([False, False, False], [True, True, True]))
    assert not agg["pass_at_3"] and not agg["consistent_at_3"]
    assert agg["capability_gap"] == 0


def test_search_consistency():
    assert aggregate(_runs([True, True, True], [True, True, True]))["search_consistency"]
    assert not aggregate(_runs([True, True, True], [True, False, True]))["search_consistency"]
