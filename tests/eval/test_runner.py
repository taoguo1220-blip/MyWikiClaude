import json

import pytest

from conftest import Block
from wikiqa.eval import runner
from wikiqa.eval.questions import Question
from wikiqa.eval.scorer import QuestionResult, RunResult


WIKI_Q = Question("Who invented the telephone?", ["Bell"], True, False)
FALLBACK_Q = Question("What am I thinking?", [], True, True)


# --- T5.6 ---

def test_three_runs(monkeypatch):
    seen = []

    def fake_run_turn(messages, **kw):
        seen.append(len(messages))
        messages.append({"role": "assistant", "content": [Block("tool_use", name="search_wikipedia", id="t")]})
        return "Bell. Source: Wikipedia"

    monkeypatch.setattr(runner, "run_turn", fake_run_turn)
    monkeypatch.setattr(runner, "judge_quality", lambda *a, **k: 5)
    result = runner.run_question(WIKI_Q, subject_client=None, judge_client=None, http_client=None)
    assert len(result.runs) == 3


def test_single_turn(monkeypatch):
    seen = []

    def fake_run_turn(messages, **kw):
        seen.append(len(messages))
        return "Bell. Source: Wikipedia"

    monkeypatch.setattr(runner, "run_turn", fake_run_turn)
    monkeypatch.setattr(runner, "judge_quality", lambda *a, **k: 5)
    runner.run_question(WIKI_Q, subject_client=None, judge_client=None, http_client=None)
    assert seen == [1, 1, 1]  # each run starts fresh with just the question


def test_fallback_uses_fallback_scorer(monkeypatch):
    def fake_run_turn(messages, **kw):
        messages.append({"role": "assistant", "content": [Block("tool_use", name="search_wikipedia", id="t")]})
        return "Wikipedia did not have a sufficient answer. Based on my training knowledge: x"

    def boom_judge(*a, **k):
        raise AssertionError("judge should not run on fallback path")

    monkeypatch.setattr(runner, "run_turn", fake_run_turn)
    monkeypatch.setattr(runner, "judge_quality", boom_judge)
    result = runner.run_question(FALLBACK_Q, subject_client=None, judge_client=None, http_client=None)
    assert result.runs[0].composite == 1.0  # search + ack + label
    assert result.runs[0].passed


# --- T5.7 incremental + partial-on-failure ---

def _dummy_result(q):
    runs = [RunResult("a", True, 5, 1.0, True)]
    return QuestionResult(q.question, q.expects_fallback, runs, 1.0, True, True, True, 0)


def test_incremental_write(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "run_question", lambda q, **k: _dummy_result(q))
    out = tmp_path / "eval-results.json"
    qs = [WIKI_Q, FALLBACK_Q]
    runner.run_eval(subject_client=object(), judge_client=object(), http_client=object(),
                    out_path=str(out), questions=qs)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data["questions"]) == 2


def test_partial_on_failure(monkeypatch, tmp_path):
    calls = {"n": 0}

    def flaky(q, **k):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("boom")
        return _dummy_result(q)

    monkeypatch.setattr(runner, "run_question", flaky)
    out = tmp_path / "eval-results.json"
    qs = [WIKI_Q, FALLBACK_Q, WIKI_Q]
    with pytest.raises(RuntimeError):
        runner.run_eval(subject_client=object(), judge_client=object(), http_client=object(),
                        out_path=str(out), questions=qs)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data["questions"]) == 2  # first two persisted before the failure
