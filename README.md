# Wikipedia QA

A CLI that answers questions by combining **Claude** (via the Anthropic API) with **live Wikipedia retrieval** through a self-built `search_wikipedia` tool — plus an automated eval suite that measures answer quality. No hosted search/RAG tools are used; the retrieval loop is designed from scratch.

Full spec: [docs/specs/](docs/specs/) (requirements, design, per-feature tasks).

## What it does

- Claude decides when to call `search_wikipedia`, retries with refined queries (up to 3×), synthesizes an answer, and **cites the Wikipedia article(s)** used.
- If Wikipedia can't answer, it falls back to the model's training knowledge and **says so explicitly**, labelling the answer as such.
- Interactive REPL streams the model's **thinking** and **answer** live; press **Esc** to interrupt.
- An eval suite runs each test question 3× and reports capability (`pass@3`) vs. reliability (`consistent@3`).

## Setup

```bash
git clone <repo> && cd <repo>
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # add your ANTHROPIC_API_KEY
```

## Usage

```bash
python -m wikiqa            # interactive REPL (reset = clear history, quit = exit, Esc = interrupt)
python -m wikiqa --demo     # 5 pre-selected questions, runs unattended
python -m wikiqa --eval     # eval suite -> prints a table, writes eval-results.json
```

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
