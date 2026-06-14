# Feature 3 — REPL & CLI

> Spec-in-code rule and test-level legend: see [../tasks.md](../tasks.md). Refs: [requirements.md](../requirements.md), [design.md](../design.md) §2 (Session/Interrupt), §9.

**Modules:** `wikiqa/repl.py`, `wikiqa/__main__.py`. Keep pure logic (input classification, round/snapshot handling, event rendering) in separate functions so UT need no terminal.

### Helper exception
```python
class Aborted(Exception):  # raised when Esc fires mid-round
    pass
```

---

## T3.1 — REPL skeleton + history

**Implements:** FR-6, FR-10

**Signatures:**
- `def classify_input(line: str) -> tuple[str, str]` → `("quit","")` for `quit`/`exit` (case-insensitive, stripped), `("reset","")` for `reset`, else `("ask", line)`.
- `def run_repl(*, anthropic_client, http_client) -> None` — `prompt_toolkit` loop holding `messages: list[dict]`; on `reset` set `messages.clear()`; on `quit` return; on `ask` call the round handler (T3.3).

**Tests (UT)** — `tests/test_repl.py`:
- `test_classify_quit`: `"quit"`, `"  EXIT "` → `("quit","")`.
- `test_classify_reset`: `"reset"` → `("reset","")`.
- `test_classify_ask`: `"who invented radio?"` → `("ask","who invented radio?")`.
- `test_history_accumulates`: drive `run_repl` with a fake `prompt_session` feeding two questions then `quit`, and a stubbed agent that appends turns → `messages` grew across both questions.
- `test_reset_clears`: after `reset`, `messages == []`.

**Done when:** UT pass.

---

## T3.2 — Streaming display routing

**Implements:** FR-11, FR-12

**Signature:** `def render_event(event) -> tuple[str, str]` mapping agent events (feature 2 T2.5) to `(channel, styled_text)`:
- `("thinking", t)` → `("thinking", <dim style>)` (e.g. `rich` `[dim]…[/dim]`, prefixed once with a `Thinking…` label by the caller).
- `("answer", t)` → `("answer", <normal style>)`.
- `("search", q)` → `("status", f"🔍 {q}")`.
- Plus a `consulted_articles(messages) -> list[str]` extracting titles from `tool_result` content for the post-answer "Sources consulted" line.

**Tests (UT):**
- `test_render_thinking_dimmed`: thinking event → channel `"thinking"`, styled text contains the dim marker.
- `test_render_answer_normal`: answer event → channel `"answer"`, no dim marker.
- `test_render_search_status`: search event → channel `"status"`, contains the query.
- `test_consulted_articles`: messages with two `tool_result`s → returns both titles.

**Done when:** UT pass.

---

## T3.3 — Esc interrupt + atomic discard

**Implements:** FR-13

**Signature:** `def run_round(messages: list[dict], question: str, *, agent_call) -> str | None`
**Behavior:**
1. `snapshot = copy.deepcopy(messages)`.
2. `messages.append({"role": "user", "content": question})`.
3. `try: return agent_call(messages)` — `agent_call` drives the streaming agent and may raise `Aborted` when Esc fires.
4. `except Aborted: messages[:] = snapshot; return None`.

Esc wiring: a `prompt_toolkit` key binding (or background key reader) active during streaming raises `Aborted` / closes the stream. `run_repl` prints "(interrupted)" and re-prompts when `run_round` returns `None`.

**Tests (UT):**
- `test_abort_restores_snapshot`: `agent_call` that appends an assistant `tool_use` turn then raises `Aborted` → after `run_round`, `messages` equals the pre-call state (deep equality); return value `None`.
- `test_abort_no_dangling_tool_use`: after the aborted round, no message has an unanswered `tool_use` block.
- `test_normal_round_commits`: `agent_call` that returns `"ans"` → `messages` retains the user turn + whatever the agent appended; return `"ans"`.

**Done when:** UT pass.

---

## T3.4 — `__main__` mode wiring

**Implements:** FR-6

**Signature:** `def main(argv: list[str] | None = None) -> None`
**Behavior:** `load_dotenv()`; `argparse` with mutually-exclusive `--demo` / `--eval`; construct the shared `anthropic.Anthropic()` + `httpx.Client`; dispatch: `--demo` → `run_demo(...)`, `--eval` → `run_eval(...)`, else `run_repl(...)`.

**Tests (UT, monkeypatched entry fns):** `tests/test_main.py`:
- `test_dispatch_repl`: `main([])` calls `run_repl` once.
- `test_dispatch_demo`: `main(["--demo"])` calls `run_demo` once.
- `test_dispatch_eval`: `main(["--eval"])` calls `run_eval` once.
- `test_demo_eval_mutually_exclusive`: `main(["--demo","--eval"])` raises `SystemExit` (argparse error).

**Done when:** UT pass.

## Feature done when
T3.1–T3.4 pass; manual terminal check: streaming shows dimmed thinking then answer, `Esc` aborts and re-prompts with history intact, mode flags dispatch correctly.
