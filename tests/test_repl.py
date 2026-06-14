import pytest

from conftest import Block
from wikiqa import repl
from wikiqa.repl import (
    Aborted,
    classify_input,
    consulted_articles,
    render_event,
    run_round,
    search_status,
)


# --- T3.1 classify + loop ---

def test_classify_quit():
    assert classify_input("quit") == ("quit", "")
    assert classify_input("  EXIT ") == ("quit", "")


def test_classify_reset():
    assert classify_input("reset") == ("reset", "")


def test_classify_ask():
    assert classify_input("who invented radio?") == ("ask", "who invented radio?")


def test_history_accumulates():
    questions = iter(["q1", "q2", "quit"])

    def round_handler(messages, q):
        messages.append({"role": "user", "content": q})
        messages.append({"role": "assistant", "content": [Block("text", text="a")]})
        return "a"

    msgs = repl._repl_loop(round_handler, lambda: next(questions), out=lambda *a, **k: None)
    assert sum(1 for m in msgs if m["role"] == "user") == 2


def test_reset_clears():
    questions = iter(["q1", "reset", "quit"])

    def round_handler(messages, q):
        messages.append({"role": "user", "content": q})
        return "a"

    msgs = repl._repl_loop(round_handler, lambda: next(questions), out=lambda *a, **k: None)
    assert msgs == []


# --- T3.2 display routing ---

def test_render_thinking_dimmed():
    channel, text = render_event(("thinking", "pondering"))
    assert channel == "thinking"
    assert "[dim]" in text


def test_render_answer_normal():
    channel, text = render_event(("answer", "the answer"))
    assert channel == "answer"
    assert "[dim]" not in text
    assert text == "the answer"


def test_render_search_status():
    channel, text = render_event(("search", "telephone"))
    assert channel == "status"
    assert "telephone" in text


def test_consulted_articles():
    messages = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": [Block("tool_use", name="search_wikipedia", id="t1")]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "Title: Alpha\nURL: x\nSummary: a"},
        ]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t2", "content": "Title: Beta\nURL: y\nSummary: b"},
        ]},
    ]
    assert consulted_articles(messages) == ["Alpha", "Beta"]


def test_search_status_not_used():
    status = search_status(0, [])
    assert "NOT used" in status
    assert "model's own knowledge" in status


def test_search_status_used_singular():
    status = search_status(1, ["Alpha"])
    assert "used (1 search)" in status
    assert "NOT used" not in status
    assert "Alpha" in status


def test_search_status_used_plural():
    status = search_status(2, [])
    assert "used (2 searches)" in status


def test_search_status_reused_context():
    # No search this turn, but the answer cited Wikipedia -> reused from context.
    status = search_status(0, [], cited=True)
    assert "reused" in status
    assert "model's own knowledge" not in status
    assert "NOT used" not in status


def test_consulted_articles_current_round_only():
    # A prior round searched "Alpha"; the current round (after round_start) did not search.
    messages = [
        {"role": "user", "content": "prior question"},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "Title: Alpha\nURL: x\nSummary: a"},
        ]},
        # round_start marks the boundary of the new round:
        {"role": "user", "content": "calculate 2+2"},
        {"role": "assistant", "content": [Block("text", text="4")]},
    ]
    round_start = 2
    assert consulted_articles(messages[round_start:]) == []  # no leak from the prior round


# --- T3.3 Esc interrupt + atomic discard ---

def test_abort_restores_snapshot():
    messages = []

    def agent_call(msgs):
        msgs.append({"role": "assistant", "content": [Block("tool_use", name="search_wikipedia", id="t1")]})
        raise Aborted()

    out = run_round(messages, "q", agent_call=agent_call)
    assert out is None
    assert messages == []


def test_abort_no_dangling_tool_use():
    messages = [{"role": "user", "content": "earlier"},
                {"role": "assistant", "content": [Block("text", text="prior")]}]
    snapshot_len = len(messages)

    def agent_call(msgs):
        msgs.append({"role": "assistant", "content": [Block("tool_use", name="search_wikipedia", id="t1")]})
        raise Aborted()

    run_round(messages, "q", agent_call=agent_call)
    assert len(messages) == snapshot_len
    for m in messages:
        if isinstance(m["content"], list):
            assert not any(getattr(b, "type", None) == "tool_use" for b in m["content"])


def test_normal_round_commits():
    messages = []

    def agent_call(msgs):
        msgs.append({"role": "assistant", "content": [Block("text", text="ans")]})
        return "ans"

    out = run_round(messages, "q", agent_call=agent_call)
    assert out == "ans"
    assert messages[0] == {"role": "user", "content": "q"}
    assert len(messages) == 2
