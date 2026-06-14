# Requirements — Wikipedia QA System

## Purpose

A CLI tool that answers user questions by combining Claude (via the Anthropic API) with live Wikipedia retrieval through a `search_wikipedia` tool, plus an automated eval suite that measures answer quality. Built for an assignment whose deliverables are: a runnable prototype, an eval suite, and a written + recorded design rationale.

## Constraints (from the assignment)

| ID | Constraint |
|---|---|
| C-1 | Must use an Anthropic model via the Anthropic API; the model used must be stated in the writeup |
| C-2 | Must **not** use built-in hosted search/RAG tools (e.g. Anthropic `web_search`, OpenAI browsing). The retrieval system is self-designed |
| C-3 | Wikipedia data source is free choice (live API, dump, or local index) — focus is prompt quality and eval design, not a production search system |
| C-4 | Must be runnable by a reviewer with clear setup instructions and a demo/sample mode |

## Functional Requirements

| ID | Requirement |
|---|---|
| FR-1 | The system accepts a natural-language question and returns a natural-language answer |
| FR-2 | The system calls `search_wikipedia(query)` to retrieve Wikipedia content before answering factual questions |
| FR-3 | The system retries with a refined query if the first Wikipedia result is irrelevant (up to 3 attempts per question) |
| FR-4 | Every factual answer cites the Wikipedia article(s) used |
| FR-5 | When Wikipedia cannot answer after 3 attempts, the system falls back to Claude's training knowledge, explicitly states that Wikipedia did not have a sufficient answer and why, and clearly labels the response as coming from the model's training knowledge rather than Wikipedia |
| FR-6 | The CLI provides three modes: interactive REPL, demo (automated), and eval |
| FR-7 | Demo mode runs pre-selected questions without user input, for reviewer convenience |
| FR-8 | Eval mode runs each test question 3 times using default API sampling and reports `pass@1`, `pass@3`, `consistent@3`, and `search_consistency` per question, plus an aggregate summary written to `eval-results.json` |
| FR-9 | Setup works from a fresh clone with only a virtualenv + `pip install -r requirements.txt` + `.env` configuration |
| FR-10 | The REPL maintains conversation history within a session (multi-turn); each eval question is independent (single-turn) |
| FR-11 | In REPL and demo modes, the system streams the response to the user as it is generated, not only when complete |
| FR-12 | The system streams the model's thinking/reasoning to the user, visually distinguished from the final answer |
| FR-13 | In the REPL, pressing `Esc` while the model is thinking or answering aborts the current generation immediately and returns to the prompt, leaving conversation history in a consistent state |

## Non-Functional Requirements

Scope: single-user CLI prototype. Enterprise concerns (horizontal scaling, HA SLAs) are out of scope.

### Scalability
- Single concurrent user (CLI). No concurrency requirement.
- Eval runs sequentially; ~20 questions × 3 runs is acceptable (~minutes). Parallel eval is future work.
- Live Wikipedia API has no rate-limit concern at prototype scale.

### Availability
- Wikipedia call failures return an error string the model can reason about; the model then falls back (FR-5).
- Anthropic API failures surface to the user in the REPL; eval runs write partial results rather than losing all data.

### Performance
| Operation | Target |
|---|---|
| REPL time-to-first-token | < 3 seconds (via streaming) |
| REPL end-to-end latency | < 8 seconds per question |
| Wikipedia call timeout | 5 seconds |
| Claude call timeout | 30 seconds |
| Full eval run | < 10 minutes for 20 questions |

### Durability
- Eval results written to `eval-results.json` incrementally (after each question) to survive a mid-run failure.
- REPL conversation history is in-memory only; never persisted across sessions.
- API keys live in a gitignored `.env`; documented in `.env.example`.

### Consistency (correctness stability)
- All runs use the API's default sampling (no temperature override).
- Eval runs each question 3× so capability (`pass@3`) and reliability (`consistent@3`) can be distinguished.
- "Consistency" means *correctness stability* — reliably producing a correct answer across runs — not identical output text.

## Quality / Eval Requirements

The eval measures two answer paths with different criteria.

### Wikipedia path (question is answerable via Wikipedia)
A run is "correct" when its composite score ≥ 0.70, weighted:
- Factual coverage (keyword match against expected facts): 40%
- Search utilization (did it call `search_wikipedia`?): 20%
- LLM-judge quality (1–5 on relevance, accuracy, clarity): 30%
- Citation present: 10%

### Fallback path (Wikipedia cannot answer — FR-5)
Behavior is scored, **not** the factual accuracy of the training-knowledge answer (evaluating open-ended LLM knowledge is out of scope):
- Search attempted before giving up: 40%
- Failure explicitly acknowledged with reason: 40%
- Answer labeled as from training knowledge: 20%

### Capability vs. reliability
From the 3 runs per question: `pass@1`, `pass@3` (correct ≥1/3 — capability), `consistent@3` (correct 3/3 — reliability), `search_consistency` (same search decision across runs). Suite pass threshold: composite ≥ 0.70.

## Scope Decisions

### In scope
- Interactive multi-turn REPL within a session; `reset` to clear history.
- Configurable model selection via env vars (`QA_MODEL`, `JUDGE_MODEL`).
- Streaming output incl. thinking; `Esc` to interrupt.

### Out of scope (explicitly excluded for the initial version)
- **Cross-session persistence** — reviewer can restart and re-demo.
- **Context window management** (compaction/pruning/summarization) — ample headroom: one Q&A round ≈ 2,000 incremental tokens vs. a 1M-token window (~500 rounds); a human session runs far fewer.
- **Model cascading / routing** — single model per role keeps the eval interpretable; env-var config is the future seam.
- **Eval of training-knowledge factual accuracy** on the fallback path — only fallback *behavior* is scored.

## Acceptance Criteria

- A reviewer can clone, install, configure `.env`, and run `python -m wikiqa --demo` to see the system work without typing.
- The REPL answers a factual question (e.g. "Who invented the telephone?") with a Wikipedia citation, streaming thinking then answer, and `Esc` cleanly aborts.
- `python -m wikiqa --eval` produces a results table and `eval-results.json` with the metrics above; suite pass rate ≥ 70%.
- The writeup states the exact model(s) used.
