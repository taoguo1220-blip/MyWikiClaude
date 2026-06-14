# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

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
```

There is no separate lint step configured.

## Architecture

- `wikiqa/__main__.py` — argparse dispatch (REPL / `--demo` / `--eval`).
- `wikiqa/agent.py` — the Claude tool-use loop. `run_turn` (non-streaming, used by eval) and `stream_turn` (yields `("thinking"|"answer"|"search"|"done", payload)` events, used by REPL/demo). Both mutate the `messages` list in place; max 5 iterations; thinking blocks are appended unchanged (API requirement).
- `wikiqa/prompts.py` — system prompt + `search_wikipedia` tool schema.
- `wikiqa/tools/wikipedia.py` — `search_wikipedia(query, client)`: MediaWiki search → REST summary; injected `httpx` client; never raises (returns error strings). Requires a `User-Agent` header (Wikipedia 403s without one).
- `wikiqa/repl.py` — REPL orchestration. Pure helpers (`classify_input`, `render_event`, `consulted_articles`, `run_round`, `_repl_loop`) are unit-tested; `run_repl` wires prompt_toolkit + an Esc watcher. `Esc` aborts via atomic snapshot/restore of history.
- `wikiqa/eval/` — `questions.py` (20: 16 wiki + 4 fallback), `scorer.py` (pure; composites + pass@k), `judge.py` (independent Opus judge), `runner.py` (3-run sweep, incremental writes), `report.py` (rich table + JSON).

## Models

QA system + eval subject: `claude-sonnet-4-6` (`QA_MODEL`). Eval judge: `claude-opus-4-8` (`JUDGE_MODEL`). Subject and eval-subject deliberately share `QA_MODEL` so the eval measures what ships.

## Testing conventions

TDD. Unit tests stub only external boundaries — Wikipedia via `httpx.MockTransport`, Anthropic via the scripted `FakeAnthropic`/`Block`/`Resp` helpers in `tests/conftest.py`. Never mock our own code. Live calls are confined to `@pytest.mark.integration` / `@pytest.mark.e2e`.
