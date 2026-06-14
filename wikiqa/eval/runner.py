"""Eval runner: each question x 3 single-turn runs, scored + judged, written
incrementally to eval-results.json."""
from __future__ import annotations

from wikiqa.agent import run_turn
from wikiqa.eval.judge import judge_quality
from wikiqa.eval.questions import QUESTIONS
from wikiqa.eval.report import render_table, write_report
from wikiqa.eval.scorer import (
    PASS_THRESHOLD,
    QuestionResult,
    RunResult,
    aggregate,
    score_fallback,
    score_wikipedia,
)
from wikiqa.tools.wikipedia import HTTP_TIMEOUT

N_RUNS = 3


def _searched(messages) -> bool:
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, list):
            for block in content:
                if getattr(block, "type", None) == "tool_use":
                    return True
    return False


def run_question(q, *, subject_client, judge_client, http_client) -> QuestionResult:
    runs = []
    for _ in range(N_RUNS):
        messages = [{"role": "user", "content": q.question}]  # fresh history per run
        answer = run_turn(messages, anthropic_client=subject_client, http_client=http_client)
        searched = _searched(messages)
        if q.expects_fallback:
            llm_score = 0
            composite = score_fallback(answer, searched)
        else:
            llm_score = judge_quality(q.question, answer, anthropic_client=judge_client)
            composite = score_wikipedia(answer, q.expected_facts, searched, llm_score)
        runs.append(RunResult(answer, searched, llm_score, composite, composite >= PASS_THRESHOLD))
    return QuestionResult(q.question, q.expects_fallback, runs, **aggregate(runs))


def run_eval(
    *,
    subject_client=None,
    judge_client=None,
    http_client=None,
    out_path: str = "eval-results.json",
    questions=None,
) -> dict:
    import anthropic
    import httpx

    if subject_client is None or judge_client is None:
        from wikiqa._env import require_api_key

        require_api_key()

    own_subject = subject_client is None
    own_judge = judge_client is None
    own_http = http_client is None
    subject_client = subject_client or anthropic.Anthropic()
    judge_client = judge_client or anthropic.Anthropic()
    http_client = http_client or httpx.Client(timeout=HTTP_TIMEOUT)
    questions = QUESTIONS if questions is None else questions

    results = []
    try:
        for q in questions:
            results.append(
                run_question(
                    q,
                    subject_client=subject_client,
                    judge_client=judge_client,
                    http_client=http_client,
                )
            )
            write_report(results, out_path)  # incremental: survive a mid-run failure
        render_table(results)
        return write_report(results, out_path)
    finally:
        if own_http:
            http_client.close()
        if own_subject and hasattr(subject_client, "close"):
            subject_client.close()
        if own_judge and hasattr(judge_client, "close"):
            judge_client.close()
