"""Interactive REPL: streaming display, Esc interrupt, multi-turn history.

Pure orchestration (`classify_input`, `render_event`, `consulted_articles`,
`run_round`, `_repl_loop`) is separated from terminal I/O so it is unit-testable
without a real terminal. `run_repl` wires the real prompt_toolkit session and
streaming agent.
"""
from __future__ import annotations

import copy
import threading

from wikiqa.agent import stream_turn
from wikiqa.citation import has_citation
from wikiqa.tools.wikipedia import HTTP_TIMEOUT

try:
    import msvcrt  # Windows single-key reader for the Esc watcher
except ImportError:  # pragma: no cover - non-Windows fallback
    msvcrt = None


class Aborted(Exception):
    """Raised when Esc interrupts a generation mid-round."""


def classify_input(line: str) -> tuple[str, str]:
    """Classify a REPL input line into (kind, payload)."""
    stripped = line.strip()
    low = stripped.lower()
    if low in ("quit", "exit"):
        return ("quit", "")
    if low == "reset":
        return ("reset", "")
    return ("ask", stripped)


def render_event(event: tuple) -> tuple[str, str]:
    """Map an agent event to a (channel, styled_text) pair for display."""
    channel, payload = event
    if channel == "thinking":
        return ("thinking", f"[dim]{payload}[/dim]")
    if channel == "answer":
        return ("answer", payload)
    if channel == "search":
        return ("status", f"[cyan]🔍 {payload}[/cyan]")
    return ("status", str(payload))


def search_status(search_count: int, articles: list[str], *, cited: bool = False) -> str:
    """Explicit per-answer indicator of whether Wikipedia search was used.

    Three states: searched this turn; not searched but the answer reused a prior
    Wikipedia result from earlier in the conversation (cited); or answered purely
    from the model's own knowledge.
    """
    if search_count > 0:
        plural = "es" if search_count != 1 else ""
        sources = f" — sources: {', '.join(articles)}" if articles else ""
        return f"🔎 Wikipedia search: used ({search_count} search{plural}){sources}"
    if cited:
        return (
            "🔎 Wikipedia search: not used this turn — reused Wikipedia information "
            "already retrieved earlier in this conversation."
        )
    return "🔎 Wikipedia search: NOT used — answered from the model's own knowledge."


def consulted_articles(messages: list[dict]) -> list[str]:
    """Extract Wikipedia article titles from tool_result blocks in history."""
    titles = []
    for msg in messages:
        content = msg.get("content")
        if msg.get("role") != "user" or not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                text = block.get("content", "")
                if isinstance(text, str) and text.startswith("Title: "):
                    titles.append(text.split("\n", 1)[0][len("Title: "):])
    return titles


def run_round(messages: list[dict], question: str, *, agent_call) -> str | None:
    """Run one Q&A round atomically. On Esc (Aborted), restore pre-round history.

    Returns the answer text, or None if interrupted.
    """
    snapshot = copy.deepcopy(messages)
    messages.append({"role": "user", "content": question})
    try:
        return agent_call(messages)
    except Aborted:
        messages[:] = snapshot
        return None


def _repl_loop(round_handler, prompt_fn, out=print) -> list[dict]:
    """Pure REPL orchestration. round_handler(messages, question) -> str | None."""
    messages: list[dict] = []
    while True:
        try:
            line = prompt_fn()
        except (EOFError, KeyboardInterrupt):
            return messages
        kind, payload = classify_input(line)
        if kind == "quit":
            return messages
        if kind == "reset":
            messages.clear()
            out("(history cleared)")
            continue
        if not payload:
            continue
        answer = round_handler(messages, payload)
        if answer is None:
            out("(interrupted)")
    return messages  # pragma: no cover


# --- Real wiring (manual-check; not part of the UT suite) ---

def _watch_esc(stop: threading.Event, worker: threading.Thread) -> None:  # pragma: no cover
    """Set `stop` if Esc is pressed while the worker thread runs (Windows)."""
    if msvcrt is None:
        worker.join()
        return
    while worker.is_alive():
        if msvcrt.kbhit() and msvcrt.getwch() == "\x1b":  # Esc
            stop.set()
            return
        threading.Event().wait(0.05)


def _drive_stream(messages, *, anthropic_client, http_client, console):  # pragma: no cover
    """Stream a turn to the console; raise Aborted if Esc is pressed."""
    stop = threading.Event()
    result: dict = {}
    round_start = len(messages)  # only report sources consulted in THIS round

    def worker():
        thinking_started = False
        search_count = 0
        try:
            for event in stream_turn(
                messages, anthropic_client=anthropic_client, http_client=http_client
            ):
                if stop.is_set():
                    raise Aborted()
                channel, text = render_event(event)
                if event[0] == "search":
                    search_count += 1
                if channel == "thinking" and not thinking_started:
                    console.print("[dim]Thinking…[/dim]")
                    thinking_started = True
                if event[0] == "done":
                    result["answer"] = event[1]
                elif channel == "answer":
                    console.print(text, end="")
                else:
                    console.print(text)
            result["search_count"] = search_count
        except Aborted:
            result["aborted"] = True

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    _watch_esc(stop, t)
    t.join()
    if result.get("aborted"):
        raise Aborted()
    answer = result.get("answer", "") or ""
    articles = consulted_articles(messages[round_start:])
    status = search_status(result.get("search_count", 0), articles, cited=has_citation(answer))
    console.print(f"\n[dim]{status}[/dim]")
    return result.get("answer")


def run_repl(*, anthropic_client=None, http_client=None) -> None:  # pragma: no cover
    """Start the interactive REPL with the real agent + prompt_toolkit."""
    import anthropic
    import httpx
    from prompt_toolkit import PromptSession
    from rich.console import Console

    if anthropic_client is None:
        from wikiqa._env import require_api_key

        require_api_key()

    console = Console()
    own_anthropic = anthropic_client is None
    own_http = http_client is None
    anthropic_client = anthropic_client or anthropic.Anthropic()
    http_client = http_client or httpx.Client(timeout=HTTP_TIMEOUT)
    session = PromptSession()

    def round_handler(messages, question):
        def agent_call(msgs):
            return _drive_stream(
                msgs,
                anthropic_client=anthropic_client,
                http_client=http_client,
                console=console,
            )

        return run_round(messages, question, agent_call=agent_call)

    console.print("[bold]Wikipedia QA[/bold] — ask a question. 'reset' clears history, "
                  "'quit' exits, Esc interrupts.")
    try:
        _repl_loop(round_handler, lambda: session.prompt("> "), out=console.print)
    finally:
        if own_http:
            http_client.close()
        if own_anthropic and hasattr(anthropic_client, "close"):
            anthropic_client.close()
