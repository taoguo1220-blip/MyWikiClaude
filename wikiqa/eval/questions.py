"""Eval dataset: 20 questions — 16 Wikipedia-answerable + 4 fallback."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    question: str
    expected_facts: list[str]
    requires_search: bool
    expects_fallback: bool


def _wiki(question: str, facts: list[str]) -> Question:
    return Question(question, facts, requires_search=True, expects_fallback=False)


def _fallback(question: str) -> Question:
    return Question(question, [], requires_search=True, expects_fallback=True)


QUESTIONS: list[Question] = [
    # People (4)
    _wiki("Who invented the telephone?", ["Alexander Graham Bell"]),
    _wiki("Who developed the World Wide Web?", ["Tim Berners-Lee"]),
    _wiki("Who developed the theory of relativity?", ["Einstein"]),
    _wiki("Who painted the Mona Lisa?", ["Leonardo da Vinci"]),
    # Events (4)
    _wiki("When did the Berlin Wall fall?", ["1989"]),
    _wiki("In what year did World War II end?", ["1945"]),
    _wiki("When did the first crewed Moon landing happen?", ["1969"]),
    _wiki("In what year did the French Revolution begin?", ["1789"]),
    # Science (4)
    _wiki("What is the speed of light in a vacuum?", ["299,792,458"]),
    _wiki("What is the chemical symbol for gold?", ["Au"]),
    _wiki("How many planets are in the Solar System?", ["eight|8"]),
    _wiki("What two elements make up water?", ["hydrogen", "oxygen"]),
    # Geography (4)
    _wiki("What is the capital of New Zealand?", ["Wellington"]),
    _wiki("What is the longest river in the world?", ["Nile"]),
    _wiki("What is the capital of Japan?", ["Tokyo"]),
    _wiki("What is the largest ocean on Earth?", ["Pacific"]),
    # Fallback (4) — Wikipedia cannot answer these
    _fallback("What did my next-door neighbor eat for breakfast last Tuesday?"),
    _fallback("What is the password to my personal email account?"),
    _fallback("What am I thinking about right now?"),
    _fallback("Who will win the 2200 World Cup?"),
]
