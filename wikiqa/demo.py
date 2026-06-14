"""Demo mode: run a fixed showcase unattended so a reviewer sees the system
(and its reasoning) without typing."""
from __future__ import annotations

from wikiqa.agent import stream_turn
from wikiqa.citation import has_citation
from wikiqa.repl import consulted_articles, render_event, search_status
from wikiqa.tools.wikipedia import HTTP_TIMEOUT

DEMO_QUESTIONS = [
    "Who invented the telephone?",                 # people (search)
    "When did the Berlin Wall fall?",              # event (search)
    "What is the speed of light?",                 # science (search)
    "What is the capital of New Zealand?",         # geography (search)
    # Fallback showcase — Wikipedia cannot answer this:
    "What did my next-door neighbor eat for breakfast last Tuesday?",
]


def run_demo(*, anthropic_client=None, http_client=None, console=None) -> None:
    import anthropic
    import httpx
    from rich.console import Console

    if anthropic_client is None:
        from wikiqa._env import require_api_key

        require_api_key()

    own_anthropic = anthropic_client is None
    own_http = http_client is None
    anthropic_client = anthropic_client or anthropic.Anthropic()
    http_client = http_client or httpx.Client(timeout=HTTP_TIMEOUT)
    console = console or Console()

    try:
        for question in DEMO_QUESTIONS:
            console.print(f"\n[bold]Q: {question}[/bold]")
            messages = [{"role": "user", "content": question}]
            thinking_started = False
            search_count = 0
            answer = ""
            for event in stream_turn(
                messages, anthropic_client=anthropic_client, http_client=http_client
            ):
                channel, text = render_event(event)
                if event[0] == "search":
                    search_count += 1
                if event[0] == "done":
                    answer = event[1]
                    continue
                if channel == "thinking" and not thinking_started:
                    console.print("[dim]Thinking…[/dim]")
                    thinking_started = True
                if channel == "answer":
                    console.print(text, end="")
                else:
                    console.print(text)
            articles = consulted_articles(messages)
            status = search_status(search_count, articles, cited=has_citation(answer))
            console.print(f"\n[dim]{status}[/dim]")
    finally:
        if own_http:
            http_client.close()
        if own_anthropic and hasattr(anthropic_client, "close"):
            anthropic_client.close()
