# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Behavioral guidelines

Merged from upstream coding guidelines. They bias toward caution over speed; use judgment on trivial tasks.

- **Think before coding.** State assumptions explicitly. If multiple interpretations exist, surface them — don't silently pick one. If something is unclear, stop and ask. (`superpowers:brainstorming` operationalizes this — see Workflow.)
- **Simplicity first.** Minimum code that solves the problem. No speculative features, no abstractions for single-use code, no unrequested configurability, no error handling for impossible scenarios. If 200 lines could be 50, rewrite. Ask: "Would a senior engineer call this overcomplicated?"
- **Surgical changes.** Touch only what the request requires. Match existing style even if you'd do it differently; don't refactor or reformat adjacent code. Remove only the imports/symbols *your* change orphaned — flag pre-existing dead code, don't delete it. Every changed line should trace to the request.
- **Goal-driven execution.** Turn each task into a verifiable goal ("fix the bug" → "write a failing test that reproduces it, then make it pass") and loop until verified — see `superpowers:verification-before-completion`.

## Workflow — Superpowers-driven SDLC

The Superpowers skills are the mandatory process for all non-trivial work here. Invoke them via the Skill tool (e.g. `superpowers:brainstorming`) and announce each as you start it. If unsure how skills work, begin with `superpowers:using-superpowers`. These are project instructions and take precedence over a skill's own defaults where they conflict; explicit user requests in turn outrank this file.

Follow the phases in order. **Work one task at a time — do not start the next task until the current one is implemented, tested, and reviewed.**

| Phase | Skill | When |
|---|---|---|
| 0. Orientation | `superpowers:using-superpowers` | Start of any session; whenever unsure which skill applies |
| 1. Brainstorm | `superpowers:brainstorming` | Before any new feature or behavior change — explore intent and design first |
| 2. Plan | `superpowers:writing-plans` | Once requirements are clear, before touching code |
| 3. Isolate (optional) | `superpowers:using-git-worktrees` | Feature work needing a workspace isolated from the current one |
| 4. Execute | `superpowers:executing-plans` (separate session, review checkpoints) or `superpowers:subagent-driven-development` (current session); `superpowers:dispatching-parallel-agents` for 2+ independent tasks | Working through the plan task by task |
| 5. Implement + test | `superpowers:test-driven-development` | Every task: failing test first, then the code (aligns with Testing conventions) |
| 6. Debug | `superpowers:systematic-debugging` | Any bug, test failure, or unexpected behavior — before proposing a fix |
| 7. Review | `superpowers:requesting-code-review` | After each task is implemented and green, before moving on |
| 8. Act on review | `superpowers:receiving-code-review` | When applying review feedback — verify it, don't rubber-stamp |
| 9. Verify | `superpowers:verification-before-completion` | Before claiming anything is done/fixed/passing, and before commits or PRs |
| 10. Finish | `superpowers:finishing-a-development-branch` | When the branch is complete and needs merge / PR / cleanup |

**Per-task loop (phases 5→7):** implement with TDD → run the relevant tests and confirm green → `superpowers:requesting-code-review` → address feedback → next task.

`superpowers:writing-skills` is meta — use it only when authoring or editing a Superpowers skill itself, not during normal feature work.

## Project

`wikiqa` — a Python CLI that answers questions using Claude + live Wikipedia retrieval (a self-built `search_wikipedia` tool), with an automated eval suite. Canonical spec lives in [docs/specs/](docs/specs/) (requirements / design / per-feature tasks). User-facing docs in [README.md](README.md); design rationale in [docs/rationale.md](docs/rationale.md).

## Stack

Python 3.10+. Key deps: `anthropic`, `httpx`, `python-dotenv`, `prompt_toolkit`, `rich`, `pytest`.

## Environment

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # set ANTHROPIC_API_KEY
```

On Windows the venv Python is `.\.venv\Scripts\python.exe`.

## Commands

```bash
python -m wikiqa            # interactive REPL
python -m wikiqa --demo     # unattended showcase
python -m wikiqa --eval     # eval suite -> eval-results.json

pytest                     # unit tests only (default; no network, no API cost)
pytest -m integration      # + live MediaWiki API
pytest -m e2e             # + live Anthropic API (needs ANTHROPIC_API_KEY)

pytest tests/test_agent.py::test_iteration_guard   # single test
pytest tests/eval/ -k scorer                       # by keyword
```

There is no separate lint step configured.

## Architecture

- `wikiqa/__main__.py` — argparse dispatch (REPL / `--demo` / `--eval`).
- `wikiqa/_env.py` — `require_api_key()`: exits with a friendly message if `ANTHROPIC_API_KEY` is unset. Called by every entry point that hits the API (skipped when a client is injected, e.g. in tests).
- `wikiqa/demo.py` — `run_demo`: replays a fixed `DEMO_QUESTIONS` list (4 search + 1 fallback) through `stream_turn`, reusing the REPL's `render_event` so demo and REPL output stay identical.
- `wikiqa/agent.py` — the Claude tool-use loop. `run_turn` (non-streaming, used by eval) and `stream_turn` (yields `("thinking"|"answer"|"search"|"done", payload)` events, used by REPL/demo). Both mutate the `messages` list in place; max 5 iterations; thinking blocks are appended unchanged (API requirement).
- `wikiqa/prompts.py` — system prompt + `search_wikipedia` tool schema.
- `wikiqa/tools/wikipedia.py` — `search_wikipedia(query, client)`: MediaWiki search → REST summary; injected `httpx` client; never raises (returns error strings). Requires a `User-Agent` header (Wikipedia 403s without one).
- `wikiqa/repl.py` — REPL orchestration. Pure helpers (`classify_input`, `render_event`, `consulted_articles`, `run_round`, `_repl_loop`) are unit-tested; `run_repl` wires prompt_toolkit + an Esc watcher. `Esc` aborts via atomic snapshot/restore of history.
- `wikiqa/eval/` — `questions.py` (20: 16 wiki + 4 fallback), `scorer.py` (pure; composites + pass@k), `judge.py` (independent Opus judge), `runner.py` (3-run sweep, incremental writes), `report.py` (rich table + JSON).

## Models

QA system + eval subject: `claude-sonnet-4-6` (`QA_MODEL`). Eval judge: `claude-opus-4-8` (`JUDGE_MODEL`). Subject and eval-subject deliberately share `QA_MODEL` so the eval measures what ships.

## Testing conventions

TDD. Unit tests stub only external boundaries — Wikipedia via `httpx.MockTransport`, Anthropic via the scripted `FakeAnthropic`/`Block`/`Resp` helpers in `tests/conftest.py`. Never mock our own code. Live calls are confined to `@pytest.mark.integration` / `@pytest.mark.e2e`.
