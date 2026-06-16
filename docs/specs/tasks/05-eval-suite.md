# Feature 5 — Eval Suite

> Spec-in-code rule and test-level legend: see [../tasks.md](../tasks.md). Refs: [requirements.md](../requirements.md) §Quality, [design.md](../design.md) §10.

**Package:** `wikiqa/eval/`. The scorer is pure (no mocks). Judge/runner use stubbed clients in UT.

### Data types (`wikiqa/eval/questions.py`, `wikiqa/eval/scorer.py`)
```python
@dataclass(frozen=True)
class Question:
    question: str
    expected_facts: list[str]
    requires_search: bool
    expects_fallback: bool

@dataclass
class RunResult:
    answer: str
    searched: bool          # did the run call search_wikipedia at least once?
    llm_score: int          # 1..5 (Wikipedia path only; 0/unused on fallback)
    composite: float
    passed: bool            # composite >= PASS_THRESHOLD

@dataclass
class QuestionResult:
    question: str
    expects_fallback: bool
    runs: list[RunResult]
    pass_at_1: float
    pass_at_3: bool
    consistent_at_3: bool
    search_consistency: bool
    capability_gap: int

PASS_THRESHOLD = 0.70
```

---

## T5.1 — Dataset

**Implements:** FR-8, Quality reqs

**Code:** `QUESTIONS: list[Question]` — 20 entries: 4 people, 4 events, 4 science, 4 geography (all `requires_search=True, expects_fallback=False`, non-empty `expected_facts`), + 4 `expects_fallback=True` (empty `expected_facts`). Example Wikipedia entry: `Question("Who invented the telephone?", ["Alexander Graham Bell"], True, False)`. An `expected_facts` entry may list interchangeable surface forms separated by `|` — e.g. the planets question uses `["eight|8"]` so either spelling counts (see T5.2). Note: `requires_search` is descriptive metadata only; the runner/scorer do not read it. The 4 `expects_fallback=True` questions are genuinely unanswerable (private facts, the future, a person's thoughts) where the correct behavior is to decline **without** searching.

**Tests (UT)** — `tests/eval/test_questions.py`:
- `test_count`: `len(QUESTIONS) == 20`.
- `test_fallback_count`: `sum(q.expects_fallback for q in QUESTIONS) == 4`.
- `test_wikipedia_entries_have_facts`: every `q` with `not q.expects_fallback` has non-empty `expected_facts`.

**Done when:** UT pass.

---

## T5.2 — Scorer primitives

**Implements:** Quality reqs

**Signatures:**
- `def keyword_coverage(answer: str, expected_facts: list[str]) -> float` — fraction of facts appearing as case-insensitive substrings; empty facts → `1.0`. A fact may declare interchangeable surface forms with `|` (e.g. `"eight|8"`); it counts as covered if **any** form appears.
- `def has_citation(answer: str) -> bool` — true if answer (lowercased) contains `"source: wikipedia"` or matches `en.wikipedia.org/wiki/`.
- `def declines_gracefully(answer: str) -> bool` — true if the answer (lowercased) contains a decline marker ("no way of knowing", "cannot", "can't", "do not have access", "impossible to answer", "unable to", etc.) — i.e. an honest "I can't / don't know" rather than a fabricated answer. Drives `score_fallback` (T5.3).
- `def acknowledges_failure(answer: str) -> bool` — contains `"wikipedia did not have a sufficient answer"` (case-insensitive). Documents the wiki-failure→training fallback protocol the system prompt produces for *factual* questions; retained as a predicate but no longer drives scoring.
- `def labels_training(answer: str) -> bool` — contains `"based on my training knowledge"` (case-insensitive). Same status as `acknowledges_failure`.

**Tests (UT)** — `tests/eval/test_scorer.py`:
- `keyword_coverage("Bell invented it in 1876", ["Bell","1876"]) == 1.0`; `(... ["Bell","Watson"]) == 0.5`; `(... ["xyz"]) == 0.0`; `(..., []) == 1.0`.
- `keyword_coverage("There are 8 planets", ["eight|8"]) == 1.0` and `(... "eight planets", ["eight|8"]) == 1.0` — `|` alternatives.
- `has_citation("… Source: Wikipedia – Bell")` True; `has_citation("see https://en.wikipedia.org/wiki/Bell")` True; `has_citation("no cite")` False.
- `declines_gracefully("I have no way of knowing that")` True; `declines_gracefully("The capital of Japan is Tokyo.")` False.
- `acknowledges_failure` / `labels_training` true on the exact phrases, false otherwise.

**Done when:** UT pass.

---

## T5.3 — Composite scores (both paths)

**Implements:** Quality reqs

**Signatures:**
- `def score_wikipedia(answer, expected_facts, searched, llm_score) -> float` = `0.4*coverage + 0.2*(searched) + 0.3*(llm_score/5) + 0.1*(has_citation)`.
- `def score_fallback(answer, searched) -> float` = `0.7*declines_gracefully(answer) + 0.3*(not searched)`. The correct response to an unanswerable question is an honest decline with **no** search, so the scorer rewards graceful declining and penalizes searching (and any fabricated answer scores ≤ 0.3).
- (booleans count as 1.0/0.0.)

**Tests (UT):**
- `score_wikipedia("Bell. Source: Wikipedia", ["Bell"], True, 5) == 1.0` (0.4+0.2+0.3+0.1).
- same but `searched=False, no citation, llm=5, coverage=1.0` → `0.4 + 0 + 0.3 + 0 == 0.70` (boundary **passes**).
- a case computing `0.69` → **fails** threshold (e.g. coverage 0.5→0.2, searched 0.2, llm 4→0.24, citation 0 = 0.64; tune facts to land just under 0.70 and assert `< PASS_THRESHOLD`).
- graceful decline, no search → `score_fallback("I have no way of knowing that", False) == 1.0`; declined but searched → `0.7` (still passes); fabricated answer, no search → `0.3` (**fails**); fabricated + searched → `0.0`.

**Done when:** UT pass.

---

## T5.4 — Pass@k aggregation

**Implements:** FR-8

**Signature:** `def aggregate(runs: list[RunResult]) -> dict` → `{pass_at_1, pass_at_3, consistent_at_3, search_consistency, capability_gap}` where `pass_at_1 = runs[0].composite`, `pass_at_3 = any(r.passed)`, `consistent_at_3 = all(r.passed)`, `search_consistency = len({r.searched for r in runs}) == 1`, `capability_gap = int(pass_at_3) - int(consistent_at_3)`.

**Tests (UT):** build `RunResult`s with chosen `passed`/`searched`:
- all pass → `pass_at_3 True, consistent_at_3 True, capability_gap 0`.
- `[T,F,F]` → `pass_at_3 True, consistent_at_3 False, capability_gap 1`.
- `[F,F,F]` → both False, gap 0.
- searched `[T,T,T]` → `search_consistency True`; `[T,F,T]` → False.

**Done when:** UT pass.

---

## T5.5 — LLM judge

**Implements:** Quality reqs (judge dimension); `JUDGE_MODEL`

**Signature:** `def judge_quality(question: str, answer: str, *, anthropic_client, judge_model: str = JUDGE_MODEL) -> int`
**Behavior:** send a rubric prompt ("Rate this answer 1–5 on relevance, accuracy, clarity. Reply with only the integer.") to `judge_model`; parse the first integer in the reply; clamp to `[1,5]`; default `1` on unparseable output.

**Tests (UT, FakeAnthropic):** `tests/eval/test_judge.py`:
- reply `"5"` → `5`; reply `"Score: 4 because…"` → `4`; reply `"garbage"` → `1`; reply `"9"` → clamped `5`.
- `fake.calls[0]["model"] == judge_model` (Opus 4.8), **not** the QA model.

**Done when:** UT pass.

---

## T5.6 — Runner: 3-run sweep

**Implements:** FR-8, FR-10 (single-turn per question)

**Signature:** `def run_question(q: Question, *, subject_client, judge_client, http_client) -> QuestionResult`
**Behavior:** for `i in range(3)`: fresh `messages=[{"role":"user","content":q.question}]`; `answer = run_turn(messages, anthropic_client=subject_client, http_client=http_client)`; `searched =` any assistant `tool_use` block in `messages`; `llm_score = judge_quality(...)` (Wikipedia path only); `composite = score_fallback(answer, searched)` if `q.expects_fallback` else `score_wikipedia(answer, q.expected_facts, searched, llm_score)`; `passed = composite >= PASS_THRESHOLD`. Then `aggregate(runs)`.

**Tests (UT, FakeAnthropic subject + stub judge):** `tests/eval/test_runner.py`:
- `test_three_runs`: `len(result.runs) == 3`.
- `test_single_turn`: each run starts from a 1-message history (no carryover between runs).
- `test_fallback_question_uses_fallback_scorer`: a fallback `Question` is scored with `score_fallback` (judge not required).

**Done when:** UT pass.

---

## T5.7 — Runner: incremental + partial-on-failure

**Implements:** NFR Durability, Availability

**Signature:** `def run_eval(*, subject_client, judge_client, http_client, out_path="eval-results.json") -> dict`
**Behavior:** iterate `QUESTIONS`; after **each** question, write the accumulated results to `out_path` (atomic: temp file + rename). On exception mid-run, the last written file remains valid JSON with the completed questions.

**Tests (UT):**
- `test_incremental_write`: after processing 2 of N questions (stub the rest to stop), `out_path` exists and parses with 2 question results.
- `test_partial_on_failure`: make `run_question` raise on the 3rd question → `out_path` still parses and contains the first 2 results.

**Done when:** UT pass (use `tmp_path` for `out_path`).

---

## T5.8 — Report

**Implements:** FR-8

**Signature:** `def write_report(results: list[QuestionResult], out_path) -> dict` (returns the JSON dict) + `def render_table(results) -> None` (rich).
**Behavior:** JSON = `{"questions": [...per-question metrics...], "aggregate": {"pass_at_1": mean, "pass_at_3": mean, "consistent_at_3": mean, "search_consistency": mean, "capability_gap": mean}}`. Table shows one row per question + an aggregate row.

**Tests (UT):**
- `test_json_shape`: output has `questions` (len == input) and `aggregate` with the 5 mean keys.
- `test_aggregate_means`: 2 questions with known per-question values → aggregate equals their means.
- `test_table_renders`: `render_table(results)` runs without raising (capture via `rich`'s test console).

**Done when:** UT pass.

## Feature done when
T5.1–T5.8 pass; `python -m wikiqa --eval` runs 3×/question, scores both paths, writes incremental `eval-results.json`, prints the table.
