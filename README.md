# Wikipedia QA

A CLI that answers questions by combining **Claude** (via the Anthropic API) with **live Wikipedia retrieval** through a self-built `search_wikipedia` tool — plus an automated eval suite that measures answer quality. No hosted search/RAG tools are used; the retrieval loop is designed from scratch.

Full spec: [docs/specs/](docs/specs/) (requirements, design, per-feature tasks).

## What it does

- Claude decides when to call `search_wikipedia`, retries with refined queries (up to 3×), synthesizes an answer, and **cites the Wikipedia article(s)** used.
- If Wikipedia can't answer, it falls back to the model's training knowledge and **says so explicitly**, labelling the answer as such.
- Interactive REPL streams the model's **thinking** and **answer** live; press **Esc** to interrupt.
- An eval suite runs each test question 3× and reports capability (`pass@3`) vs. reliability (`consistent@3`).

## Running the prototype

### Prerequisites
- **Python 3.10+** (`python --version` to check).
- An **Anthropic API key** — from https://console.anthropic.com/ → API Keys.

### 1. Install (one time)

**macOS / Linux:**
```bash
git clone <repo> && cd <repo>
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell):**
```powershell
git clone <repo>; cd <repo>
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Add your API key

```bash
cp .env.example .env            # Windows: copy .env.example .env
```
Then edit `.env` and set:
```
ANTHROPIC_API_KEY=sk-ant-...
```
(Alternatively `export ANTHROPIC_API_KEY=sk-ant-...`, or on Windows `$env:ANTHROPIC_API_KEY="sk-ant-..."`.)

### 3. Run

Once the venv is activated, `python` is the venv's Python. (If you skip activation, use `.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS/Linux.)

**See it work immediately — no typing needed:**
```bash
python -m wikiqa --demo
```
Runs 5 showcase questions (telephone, Berlin Wall, speed of light, capital of New Zealand, and one Wikipedia *can't* answer to show the fallback). For each you'll see the model's thinking (dimmed), the live searches (`🔍 query`), the answer with a `Source: Wikipedia – …` citation, and the articles consulted.

**Ask your own questions (interactive):**
```bash
python -m wikiqa
```
```
Wikipedia QA — ask a question. 'reset' clears history, 'quit' exits, Esc interrupts.
> Who invented the telephone?
Thinking…
🔍 Alexander Graham Bell telephone inventor
Alexander Graham Bell is credited with inventing the first practical telephone …
Source: Wikipedia – Alexander Graham Bell
🔎 Wikipedia search: used (1 search) — sources: Alexander Graham Bell
> what is 22*96?
Thinking…
2112
🔎 Wikipedia search: NOT used — answered from the model's own knowledge.
> quit
```
**Every answer ends with an explicit line stating whether Wikipedia search was used** (and which articles). In-session commands: **`reset`** clears history, **`quit`**/**`exit`** ends, **`Esc`** interrupts a generation.

**Run the eval suite:**
```bash
python -m wikiqa --eval
```
Runs each of 20 test questions 3× and prints a table of `pass@1` / `pass@3` / `consistent@3` / `search_consistency`, then writes detailed results to `eval-results.json`. Takes a few minutes (≈60 model calls + judging).

### Troubleshooting
- **`Error: ANTHROPIC_API_KEY is not set`** — you skipped step 2; set the key in `.env` or the environment.
- **`'python' is not recognized` / Store stub opens** — install Python from python.org (or `winget install Python.Python.3.12`), then reopen the shell.
- **`Esc` doesn't interrupt** — interrupt handling is implemented for Windows terminals; on other platforms use `Ctrl+C` to exit.

## Models

| Role | Default | Override |
|---|---|---|
| QA system (REPL + demo) **and** eval subject | `claude-sonnet-4-6` | `QA_MODEL` env var |
| Eval LLM-judge | `claude-opus-4-8` | `JUDGE_MODEL` env var |

The QA system and eval subject share `QA_MODEL` on purpose, so the eval always measures the model that ships. The judge is a separate, more capable model to avoid self-preference bias.

## Testing

```bash
pytest                     # unit tests only (fast, no network, no API cost)
pytest -m integration      # + live MediaWiki API
pytest -m e2e              # + live Anthropic API (needs ANTHROPIC_API_KEY)
```

Unit tests stub the network (`httpx.MockTransport`) and the Anthropic API (a scripted fake client), so the default run is deterministic and free.

## Layout

```
wikiqa/
  __main__.py     # CLI dispatch (REPL / --demo / --eval)
  agent.py        # Claude tool-use loop (run_turn, stream_turn)
  prompts.py      # system prompt + tool schema
  repl.py         # REPL, streaming display, Esc interrupt
  demo.py         # demo showcase
  tools/wikipedia.py   # search_wikipedia (MediaWiki)
  eval/           # questions, scorer, judge, runner, report
tests/            # mirrors wikiqa/
docs/specs/       # requirements / design / tasks
```
