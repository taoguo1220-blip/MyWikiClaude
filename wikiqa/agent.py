"""The Claude tool-use loop: drives a question to an answer, calling
``search_wikipedia`` when the model requests it.

``run_turn`` is the non-streaming path (used by eval). ``stream_turn`` yields
display events as they arrive (used by REPL/demo). Both mutate ``messages`` in
place so callers (the REPL) can snapshot/restore for interrupt handling.
"""
from __future__ import annotations

import os
from typing import Iterator

from wikiqa.prompts import SEARCH_TOOL, SYSTEM_PROMPT
from wikiqa.tools.wikipedia import search_wikipedia

QA_MODEL = os.getenv("QA_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 8192
MAX_ITERATIONS = 5
THINKING = {"type": "adaptive", "display": "summarized"}

# Event tuples yielded by stream_turn: (channel, payload)
#   ("thinking", str) | ("answer", str) | ("search", query) | ("done", final_text)


def _answer_text(content) -> str:
    return "".join(b.text for b in content if b.type == "text")


def _tool_use_blocks(content):
    return [b for b in content if b.type == "tool_use"]


def _run_searches(blocks, http_client):
    """Execute each search_wikipedia tool call; return (tool_result blocks, queries)."""
    results, queries = [], []
    for b in blocks:
        if b.name == "search_wikipedia":
            query = b.input["query"]
            queries.append(query)
            result = search_wikipedia(query, client=http_client)
        else:  # unknown tool — surface an error the model can react to
            result = f"Unknown tool: {b.name}"
        results.append({"type": "tool_result", "tool_use_id": b.id, "content": result})
    return results, queries


def _request_kwargs(messages, qa_model):
    return dict(
        model=qa_model,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        tools=[SEARCH_TOOL],
        thinking=THINKING,
        messages=messages,
    )


def run_turn(messages, *, anthropic_client, http_client, qa_model: str = QA_MODEL) -> str:
    """Drive one user turn to a final answer (non-streaming). Mutates messages."""
    resp = None
    for _ in range(MAX_ITERATIONS):
        resp = anthropic_client.messages.create(**_request_kwargs(messages, qa_model))
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            return _answer_text(resp.content)
        results, _ = _run_searches(_tool_use_blocks(resp.content), http_client)
        messages.append({"role": "user", "content": results})
    return _answer_text(resp.content) if resp is not None else ""


def stream_turn(
    messages, *, anthropic_client, http_client, qa_model: str = QA_MODEL
) -> Iterator[tuple]:
    """Drive one user turn, yielding display events. Mutates messages."""
    final = None
    for _ in range(MAX_ITERATIONS):
        with anthropic_client.messages.stream(**_request_kwargs(messages, qa_model)) as stream:
            for event in stream:
                if event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "thinking_delta":
                        yield ("thinking", delta.thinking)
                    elif delta.type == "text_delta":
                        yield ("answer", delta.text)
            final = stream.get_final_message()
        messages.append({"role": "assistant", "content": final.content})
        if final.stop_reason != "tool_use":
            yield ("done", _answer_text(final.content))
            return
        results, queries = _run_searches(_tool_use_blocks(final.content), http_client)
        for query in queries:
            yield ("search", query)
        messages.append({"role": "user", "content": results})
    yield ("done", _answer_text(final.content) if final is not None else "")
