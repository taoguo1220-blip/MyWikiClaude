"""LLM-as-judge: an independent model rates answer quality 1-5."""
from __future__ import annotations

import os
import re

JUDGE_MODEL = os.getenv("JUDGE_MODEL", "claude-opus-4-8")

_RUBRIC = (
    "You are grading an answer to a question. Rate the answer from 1 to 5 on "
    "relevance, accuracy, and clarity (5 = excellent, 1 = poor).\n\n"
    "Question: {question}\nAnswer: {answer}\n\n"
    "Reply with ONLY the integer score (1-5)."
)


def judge_quality(question: str, answer: str, *, anthropic_client, judge_model: str = JUDGE_MODEL) -> int:
    resp = anthropic_client.messages.create(
        model=judge_model,
        max_tokens=16,
        messages=[{"role": "user", "content": _RUBRIC.format(question=question, answer=answer)}],
    )
    text = "".join(b.text for b in resp.content if b.type == "text")
    match = re.search(r"\d+", text)
    if not match:
        return 1
    return max(1, min(5, int(match.group())))
