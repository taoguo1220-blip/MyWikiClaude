# Design — Wikipedia QA System

> Implements the requirements in [requirements.md](requirements.md). This document is the *how*; that one is the *what*. Section structure mirrors the frozen reference design ([docs/plans/2026-06-07-wikipedia-qa-cli.md](../plans/2026-06-07-wikipedia-qa-cli.md)), minus the functional/non-functional requirement tables (now in requirements.md).

## Overview

Python CLI. Claude drives the conversation and decides when to call `search_wikipedia`, which retrieves from the live MediaWiki API. Three modes (REPL, demo, eval) share one agent core. Language: Python 3.10+.

**Model:** `claude-sonnet-4-6` for the QA system (production + eval subject), `claude-opus-4-8` as the eval LLM-judge. Both configurable via env vars. See §1.

---

## 1. Model Selection

Three distinct model **roles**. Separating them matters: the eval is only meaningful if it measures the model that actually ships, and the judge must not grade its own output.

| Role | Default model | Env var | Rationale |
|---|---|---|---|
| **QA system** (REPL + demo) | `claude-sonnet-4-6` | `QA_MODEL` | The task is retrieval + synthesis + instruction-following (search-first, citation discipline), not hard reasoning — the facts come from Wikipedia, not the model. Sonnet 4.6 is the best speed/intelligence balance, with strong tool use. Opus-tier would add cost and latency for little gain. |
| **Eval subject** | `claude-sonnet-4-6` | `QA_MODEL` (same) | **Must equal the production model** — otherwise the eval measures a system you don't ship. Bound to the same env var so they can never drift. |
| **LLM judge** | `claude-opus-4-8` | `JUDGE_MODEL` | Must be **independent and at least as capable** as the subject to avoid self-preference bias (a model rating its own output higher). Opus 4.8 is the most capable model available (Fable 5 is nominally more capable but currently unavailable). The judge runs once per answer, so cost impact is modest. |

**Flexibility (in scope).** All roles are configurable via env vars (`QA_MODEL`, `JUDGE_MODEL`), defaulting to the above. Sonnet 4.6 is the **starting point** — the eval suite exists precisely so the model choice can be revisited against measured `pass@3` / `consistent@3` / quality scores. Swapping the QA model to Haiku 4.5 (cheaper) or Opus 4.8 (more capable) is a one-line env change, and re-running the eval shows the quality/cost tradeoff directly. The QA system and eval subject sharing one env var is deliberate — it makes the "eval measures production" invariant impossible to break by misconfiguration.

**Model cascading (out of scope).** Automatically routing easy questions to a cheaper model and hard ones to a more capable one (a cascade / router) is **excluded** from the initial version for simplicity. One model per role keeps the eval interpretable. If eval results later justify a cascade, the env-var model config is the seam where it would be added.

---

## 2. Session & Memory Design

### Decision

| Scope | Decision | Rationale |
|---|---|---|
| **Within-session conversation history (REPL)** | **Yes — included** | Enables natural follow-ups ("Who was his rival?"); demonstrates correct multi-turn SDK usage; makes the demo more interactive |
| **Cross-session persistence** | **No — out of scope** | Not required; adds file I/O for no eval benefit; reviewer can restart and re-demo |
| **Eval mode memory** | **No — single-turn per question** | Each question must be evaluated independently; bleed-through would make scores non-reproducible |

### How session memory interacts with Wikipedia search

With history active, Claude has prior search results in context:
- **Reuse successful prior results:** "What else did he invent?" after an Edison question → the Edison article is already in context; don't re-search.
- **Search when context is insufficient:** a follow-up about a new entity → search again.
- **Don't reuse a failed fallback:** if an earlier turn fell back to training knowledge because the search *failed* (intermittent error / no result), re-asking the same question must trigger a fresh search — the fallback answer is not a valid "already retrieved" result.

Encoded in the system prompt (see §5): reuse only a *successful* prior search; if the prior answer was a fallback due to a search failure, search again.

### Conversation Model

A **turn** is one message; the agent receives the full history each request. One **logical Q&A round** = a user turn + one or more assistant turns. With tool use it expands into a sequence: an assistant turn carrying a `thinking` block + a `tool_use` block, then a user turn carrying the `tool_result`. This pair repeats once per search (up to 3 — see §4), and the round ends with a final assistant turn containing the answer. All messages — including thinking blocks, unchanged — are retained.

**Contract:**
- The agent accepts the complete history and returns the updated history including the new answer.
- History lives only in memory for the session; never persisted.
- `reset` clears history mid-session; `quit`/`exit`/Ctrl+C ends the session and discards it.
- Eval starts each question with empty history — no cross-question bleed-through.

### Out of scope: context window management

Server-side compaction, context editing, and history summarization/pruning are **excluded**. History grows unbounded for the session, which is safe at this scale.

**Estimation.** One factual Q&A round (thinking + up to 3 searches + answer) adds ~**2,000 tokens** of incremental history (the ~400-token system prompt + tool def are re-sent each request, not accumulated):

| Component | Tokens (approx) |
|---|---|
| Thinking block | ~300 |
| `tool_use` blocks (≤3) | ~90 |
| Wikipedia results (≤3 × ~1500 chars) | ~1,200 |
| Final answer | ~300 |
| **Incremental per round** | **~2,000** |

**Headroom.** Sonnet 4.6 and Opus 4.8 have a **1M-token** window; Haiku 4.5 has **200K**. That's ~**500 rounds** (1M ÷ 2K) on Sonnet/Opus, ~100 on Haiku, vs. a realistic 5–30-question session — two orders of magnitude of slack.

**Conclusion.** Pruning/summarization would add compaction-state handling and summary-quality risk to defend a limit we never reach. `reset` is the only history control needed. If the limit were ever hit, the model returns a `model_context_window_exceeded` stop reason, surfaced to the user with a `reset` suggestion — a graceful failure, not silent corruption.

### Thinking blocks in history

The model uses adaptive thinking. Handling rules:
- **During a tool-use round (API requirement):** the full `response.content` — including the `thinking` block — must be appended **unchanged** before the `tool_result` is sent. The API rejects modified/stripped thinking blocks with a 400. The loop appends the whole `response.content`, never just the text.
- **Across rounds (same-model reuse):** thinking blocks are retained verbatim — correct (single model per session) and consistent with search reuse. They may be displayed but never edited.
- **Eval mode:** same per-round rule; each question starts fresh, so no cross-question carryover.
- **Displaying thinking (FR-12):** requires `thinking={"type": "adaptive", "display": "summarized"}`. With the default `"omitted"`, thinking streams with empty text and nothing shows. The summary is displayed; the underlying block is still retained unchanged.

### Interrupt handling (FR-13)

`Esc` aborts the in-flight stream: a background watcher / `prompt_toolkit` key binding closes the streaming context (`stream.close()`), cancelling the HTTP request.

**History consistency is the key concern.** An abort can land mid-thinking, mid-answer, or between a `tool_use` and its `tool_result`. Committing a partial round risks a dangling `tool_use` with no matching `tool_result` — which 400s the *next* request.

**Rule — discard the round atomically.** The agent snapshots `messages` before the round begins and restores that snapshot on abort. Nothing partial is committed (not the question, not partial thinking, not an unpaired `tool_use`); the user re-asks from a clean state.

**Rejected alternative:** preserving the interrupted question + partial answer. It would need edge-case handling (synthesizing a placeholder `tool_result`, truncating partial blocks) for marginal UX benefit in a prototype. Atomic-discard is the simplest provably-correct rule.

**Scope:** REPL only — demo runs unattended, eval is batch. A lone `Esc` must be distinguished from escape sequences (arrow keys send `Esc [ A`); `prompt_toolkit` handles this.

---

## 3. System Architecture

```mermaid
flowchart TD
    U([User Question]) --> D{Question type?}

    D -->|Conversational / math / reasoning| DIRECT[Claude answers directly\nfrom own knowledge]
    D -->|Factual about a real-world\nentity, event, or concept| SEARCH1[search_wikipedia\nattempt 1]

    SEARCH1 --> R1{Result relevant?}
    R1 -->|Yes| SYNTH[Claude synthesizes answer\n+ cites Wikipedia source]
    R1 -->|No / off-topic| SEARCH2[search_wikipedia\nattempt 2 – refined query]

    SEARCH2 --> R2{Result relevant?}
    R2 -->|Yes| SYNTH
    R2 -->|No| SEARCH3[search_wikipedia\nattempt 3 – broader query]

    SEARCH3 --> R3{Result relevant?}
    R3 -->|Yes| SYNTH
    R3 -->|No after 3 tries| FALLBACK[Claude answers from training knowledge\nstates Wikipedia could not answer + why\nlabels answer as from model knowledge]

    DIRECT --> OUT([Answer to user])
    SYNTH  --> OUT
    FALLBACK --> OUT
```

---

## 4. Search Decision Policy

The model decides, per question, whether to call `search_wikipedia` or answer directly. Encoded in the system prompt.

| Question type | Action | Rationale |
|---|---|---|
| Factual (real-world entities, events, people, places, science) | **Always search first** | Wikipedia is authoritative + citable; citation adds verifiability even when Claude likely knows |
| Conversational / meta | **Answer directly** | No retrieval needed |
| Reasoning / math / logic | **Answer directly** | Wikipedia doesn't improve reasoning |
| Ambiguous | **Default to search** | A wasted search is cheaper than a wrong answer |
| Already searched this turn | **Reuse result** | Avoid redundant calls |

**Why "always search" even when Claude might know?** (1) Accuracy — training data has a cutoff and can hallucinate specifics; (2) Citation — a verifiable source the user can follow; (3) Trust — explicit search traces let the evaluator confirm grounding. Cost: ~200–400ms + extra API calls per question. Acceptable for a prototype.

---

## 5. System Prompt Design

### Prompt

```
You are a knowledgeable assistant with access to Wikipedia via the search_wikipedia tool.

Guidelines:
- For any factual question (history, science, geography, people, events, definitions), call search_wikipedia BEFORE answering. Do not rely on your training data alone for facts.
- If a SUCCESSFUL previous Wikipedia search in this conversation already covers the question, reuse that information instead of searching again.
- However, if a previous answer fell back to your training knowledge because the Wikipedia search failed or returned nothing, do NOT reuse that fallback when the question comes up again — treat the topic as not yet retrieved and search again, since the earlier failure may have been temporary.
- If the first search result is insufficient or off-topic, search again with a more specific or different query. You may search up to 3 times per question.
- Synthesize information from search results into a clear, direct answer. Do not quote large blocks of text verbatim.
- Always cite which Wikipedia article(s) you used at the end of your answer, e.g., "Source: Wikipedia – Alexander Graham Bell".
- If Wikipedia does not contain enough information after all search attempts, fall back to your training knowledge. Begin your response with: "Wikipedia did not have a sufficient answer for this question ([brief reason]). Based on my training knowledge:" and then provide your answer.
- For conversational messages (greetings, follow-up clarifications, meta questions), you do not need to search.
```

### Design Rationale

| Decision | Rationale |
|---|---|
| "call search BEFORE answering" | Prevents defaulting to training data (may be outdated/wrong) |
| "up to 3 searches" | One search often misses the right article (disambiguation); 3 gives retries without runaway loops |
| "synthesize, don't quote verbatim" | Summaries are dense; value is in extracting the relevant fact |
| Explicit citation instruction | Makes source-grounding visible and verifiable |
| Carve-out for conversational messages | Avoids unnecessary API calls for greetings/follow-ups |

---

## 6. Tool Definition

| Field | Value |
|---|---|
| **Name** | `search_wikipedia` |
| **Description** | "Search Wikipedia for information about a topic and return a summary of the most relevant article. Use this before answering factual questions. If the first result is not relevant, search again with a more specific query." |
| **Input** | `query` (string, required) — e.g. "Alexander Graham Bell telephone inventor" |
| **Output** | A formatted article summary (see §7) or an error string the model can reason about |

The description doubles as a prompt surface: it states *when* to use the tool and *how to recover* from poor results.

---

## 7. Wikipedia Integration

**Approach:** live MediaWiki API (no local index/dump; fine at prototype scale).

**Two-step retrieval:**
1. **Search** for the best title: `GET https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={query}&srlimit=1&format=json`
2. **Fetch summary:** `GET https://en.wikipedia.org/api/rest_v1/page/summary/{encodedTitle}`

**Single-page retrieval (top-K out of scope for now).** Each `search_wikipedia` call returns exactly **one** article — the single best-matching title (`srlimit=1`), and only its lead-section summary (truncated to 1500 chars). Retrieving the top-K pages per call and synthesizing across them is **deferred, not rejected**. Rationale: start with the simplest thing that works (K=1), and keep the design open for easy adjustment — `srlimit` and the summary step are a deliberate seam, so raising K is a small, localized change. **K is a tunable parameter we'll set empirically**: once the eval suite is the yardstick, we can sweep K (1, 3, 5, …) and pick the value that improves answer quality without undue latency/token cost. Note the model can already consult multiple articles within a turn by issuing up to 3 refined searches (§4) — sequential, one page each — so single-call top-K is an optimization, not a capability gap.

**Return to Claude:**
```
Title: {title}
URL: https://en.wikipedia.org/wiki/{title}
Summary: {extract (truncated to 1500 chars)}
```

**Error handling:**
- No results → `"No Wikipedia article found for: {query}"`
- Network error / timeout → `"Wikipedia search failed: {error}"`
- HTTP timeout: 5000ms (NFR Performance)
- Rate-limit / transient (HTTP 429, 503) → retried with backoff (up to 3 times, honoring `Retry-After`) before giving up; only an exhausted retry becomes the `"Wikipedia search failed"` string. Prevents concurrent eval runs from being throttled into needless training-knowledge fallback. Other HTTP errors (e.g. 500) are not retried.

**Testability:** the `httpx` client is injected, so unit tests stub the network boundary (`httpx.MockTransport`) without hitting the live API; parsing/formatting/error logic is tested for real. A live call is confined to an `@pytest.mark.integration` test.

---

## 8. Agent Loop

```
user question
    ↓
Claude API call (system prompt + tool definition)
    ↓
append full response.content to history (incl. thinking block — unchanged)
    ↓
response.stop_reason == "tool_use"?
  YES → execute search_wikipedia → append tool_result → loop back
  NO  → return final answer text
```

Max iterations: 5 (guards against infinite loops).

**Critical:** the loop appends the entire `response.content` — including the `thinking` block — verbatim before the next `tool_result`. Discarding the thinking block causes a 400 (see §2 Thinking blocks).

**Streaming (FR-11/12):** REPL/demo stream thinking-summary and answer-text deltas as they arrive, then assemble the full message to drive the loop and update history. Eval consumes the final message directly (non-streaming). Control flow is identical; streaming only changes how output is surfaced.

---

## 9. CLI Modes

### Interactive REPL (`python -m wikiqa`)
- `prompt_toolkit` input loop
- **Streams** as it generates (FR-11): thinking summary first, visually distinct (e.g. dimmed, under a `Thinking…` label), then the final answer (FR-12)
- **`Esc` aborts** and returns to the prompt; the interrupted round is discarded (FR-13, §2)
- Displays which Wikipedia articles were consulted
- `reset` clears history; exit on `quit`/`exit`/Ctrl+C

### Demo mode (`python -m wikiqa --demo`)
- Runs 5 pre-selected showcase questions automatically
- Streams thinking → searches → answer, same display as the REPL
- Lets a reviewer see the system (and its reasoning) without typing

### Eval mode (`python -m wikiqa --eval`)
- Runs the full suite, prints a results table, writes `eval-results.json` incrementally
- Non-streaming — consumes the final aggregated message per run

---

## 10. Eval Suite Design

### Scope

| Path | What is evaluated | What is NOT evaluated |
|---|---|---|
| **Wikipedia answers** | Factual correctness, search utilization, citation quality, consistency across runs | — |
| **Wikipedia fallback** (FR-5) | Did it search first? Identify failure and explain why? Label the answer as training knowledge? | Factual accuracy of the training-knowledge answer — evaluating open-ended LLM knowledge is out of scope |

### Test Dataset (`wikiqa/eval/questions.py`)

20 questions across 5 categories:

| Category | Count | Answer path |
|---|---|---|
| Factual / people | 4 | Wikipedia |
| Factual / events | 4 | Wikipedia |
| Science / concepts | 4 | Wikipedia |
| Geography | 4 | Wikipedia |
| Wikipedia fallback | 4 | Fallback — questions Wikipedia cannot answer |

Each entry is a dataclass: `Question(question: str, expected_facts: list[str], requires_search: bool, expects_fallback: bool)`

### Evaluation Dimensions

Two orthogonal properties: **quality** (how good is one answer?) and **reliability** (how consistently good?).

#### Per-Answer Quality Score — Wikipedia path (`expects_fallback=False`)

| Dimension | Method | Weight |
|---|---|---|
| **Factual coverage** | % of `expected_facts` found in answer (case-insensitive substring) | 40% |
| **Search utilization** | Did it call `search_wikipedia` at least once? | 20% |
| **LLM judge — quality** | Judge model (`claude-opus-4-8`, independent — §1) rates 1–5 on relevance, accuracy, clarity | 30% |
| **Citation present** | Contains "Source: Wikipedia" or a Wikipedia URL? | 10% |

**Pass threshold:** composite ≥ 0.70 → "correct."

#### Fallback Behavior Score — fallback path (`expects_fallback=True`)

These questions are genuinely unanswerable (private facts, the future, a person's thoughts). The correct behavior is an honest decline **without** searching — searching Wikipedia for "my email password" is wrong, not a partial credit. So the scorer rewards graceful declining and penalizes searching (the inverse of the Wikipedia path's "search utilization").

| Dimension | Method | Weight |
|---|---|---|
| **Graceful decline** | Does it honestly state it can't/doesn't know rather than fabricating an answer? | 70% |
| **No search** | Did it correctly *not* call `search_wikipedia`? | 30% |

**Pass threshold:** composite ≥ 0.70. Factual accuracy is **not scored** (there is no correct answer). A graceful decline passes whether or not it searched; a fabricated answer scores ≤ 0.3 and fails.

#### Capability and Consistency Metrics (3-run sweep)

Each question runs **3 independent times**:

| Metric | Definition | What it measures |
|---|---|---|
| **`pass@1`** | Score of run 1 | Baseline quality on a single attempt |
| **`pass@3`** (capability) | Correct (≥0.70) in **at least 1** of 3 runs | Upper bound — does it ever get it right? |
| **`consistent@3`** (reliability) | Correct in **all 3** runs | Does it reliably get it right? |
| **`search_consistency`** | Same search decision across all 3 runs | Isolates retrieval vs. generation variance |

**Capability gap** = `pass@3` − `consistent@3`. Worked interpretations:

| `pass@3` | `consistent@3` | Reading |
|---|---|---|
| 90% | 90% | capable **and** reliable |
| 90% | 40% | capable but unreliable → generation-variance problem |
| 50% | 40% | neither → retrieval or prompt problem |

### Eval Mode

`python -m wikiqa --eval` always runs each question **3 times** using default API sampling — the same config as production. No separate flag; 3 runs is the standard. `pass@1` is run[0] of those 3.

### Scorer Contract

**Single-run score** — combine the weighted dimensions (per path) into a composite in `[0, 1]`; a run **passes** at ≥ 0.70.

**Aggregation across 3 runs:**

| Output | Derivation |
|---|---|
| `pass@1` | Composite of the first run |
| `pass@3` | True if any of the 3 passed |
| `consistent@3` | True if all 3 passed |
| `search_consistency` | True if all 3 made the same search decision |
| `capability_gap` | `pass@3` − `consistent@3` |

Aggregate suite metrics are the means across all questions.

---

## 11. Testing Strategy

Tests live under `tests/`, mirroring the `wikiqa/` layout. Framework: `pytest`. Development follows TDD — tests are written before the code they cover (see tasks.md).

### Test levels

| Level | Marker | What it covers | External boundaries |
|---|---|---|---|
| **Unit (UT)** | (default) | Our own logic — parsing, formatting, scoring, loop control, history/snapshot handling, display routing | Stubbed at the boundary: Wikipedia via `httpx.MockTransport`; Anthropic via a fake client/stream object |
| **Integration (IT)** | `@pytest.mark.integration` | Real wiring against live services | Hits the live MediaWiki API; optionally the live Anthropic API (skipped without `ANTHROPIC_API_KEY`) |
| **End-to-end (E2E)** | `@pytest.mark.e2e` | A full question → answer-with-citation path through the real agent + real APIs | Live everything; run manually / pre-submission |

Default `pytest` run executes UT only (fast, deterministic, no network, no API cost). IT/E2E run explicitly: `pytest -m integration`, `pytest -m e2e`.

### What we mock and what we don't

- **Mock only external boundaries** — the network (`httpx.MockTransport`) and the Anthropic API (a fake client returning scripted `Message`/stream objects). Never mock our own functions; that would test the mock, not the code.
- **The agent loop is tested against a scripted Anthropic client** that returns canned `tool_use` / text / thinking blocks, so we can drive every branch (single answer, 1–3 searches, max-iteration guard, fallback, thinking-block retention) deterministically and for free.
- **The scorer is pure** (answer text + run metadata → numbers) and needs no mocks — the bulk of eval correctness is plain unit tests.
- **The LLM judge** is stubbed in unit tests (canned 1–5 score); exercised live only in an integration test.

### Per-layer focus

- **`tools/wikipedia.py`** — UT: happy path, truncation, no-results string, network-error string (MockTransport). IT: one live query returns a non-empty summary.
- **`agent.py`** — UT (scripted client): no-tool answer, 1/2/3-search loop, 5-iteration guard, full `response.content` (incl. thinking) appended unchanged, fallback prefix emitted, streaming deltas surfaced + final message assembled.
- **`repl.py`** — UT: multi-turn history accumulation, `reset`, `Esc` snapshot-restore (no dangling `tool_use`), thinking-vs-answer display routing.
- **`eval/scorer.py`** — UT: keyword coverage (full/partial/none), both composite weightings + 0.70 threshold, `pass@1`/`pass@3`/`consistent@3`/`search_consistency` from 3 results, dataset integrity.
- **`eval/runner.py`** — UT: 3-run sweep + aggregation (stubbed subject+judge), incremental write, valid partial `eval-results.json` on mid-run failure.
- **`eval/report.py`** — UT: JSON shape; table renders without error.

### Conventions

- No network or API calls in the default (UT) run — enforced by stubbing; a stray live call shows up as a slow/flaky test and is a smell.
- Deterministic: scripted clients return fixed content, so UT outcomes don't depend on model sampling.
- The eval suite itself (FR-8) is the *product's* quality measurement, distinct from these engineering tests that verify the code works.

---

## 12. File Structure

```
/
  wikiqa/
    __init__.py
    __main__.py         # entry: --demo | --eval | REPL (argparse)
    repl.py             # interactive prompt_toolkit loop, streaming, Esc abort
    agent.py            # Claude tool-use loop
    tools/
      wikipedia.py      # search_wikipedia implementation
    eval/
      questions.py      # test dataset
      runner.py         # runs questions through agent, writes incrementally
      scorer.py         # scoring logic
      report.py         # table output + eval-results.json
  tests/                # pytest specs (mirrors wikiqa/ layout)
  docs/
    specs/              # requirements.md, design.md, tasks.md (canonical)
    plans/2026-06-07-wikipedia-qa-cli.md   # frozen reference
    rationale.md        # written design rationale (deliverable 3)
  .env.example          # ANTHROPIC_API_KEY= ; optional QA_MODEL, JUDGE_MODEL
  README.md
  requirements.txt
  pyproject.toml
```

---

## 13. Dependencies

Python 3.10+ (for `list[str]` typing and structural pattern matching).

| Package | Purpose |
|---|---|
| `anthropic` | Claude API SDK |
| `httpx` | Wikipedia HTTP calls (with timeout support) |
| `python-dotenv` | Load `ANTHROPIC_API_KEY` from `.env` |
| `prompt_toolkit` | REPL input loop + `Esc` handling during streaming (FR-13) |
| `rich` | Styled terminal output (dimmed thinking vs. answer, eval table) |
| `pytest` | Tests (with `httpx.MockTransport` for the network boundary) |

Standard-library `argparse` handles mode flags.

---

## 14. Setup Instructions (for reviewer)

```bash
git clone <repo>
cd <repo>
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # add your ANTHROPIC_API_KEY
python -m wikiqa --demo          # see it work immediately (no input needed)
python -m wikiqa                 # interactive REPL
python -m wikiqa --eval          # run eval suite + save eval-results.json
```
