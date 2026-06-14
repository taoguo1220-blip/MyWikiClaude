# Feature 4 — Demo Mode

> Spec-in-code rule and test-level legend: see [../tasks.md](../tasks.md). Refs: [requirements.md](../requirements.md), [design.md](../design.md) §9.

`--demo` runs a fixed showcase unattended, reusing the agent (feature 2) + rendering (feature 3).

## T4.1 — Demo mode

**Implements:** FR-6, FR-7, C-4

**Code (`wikiqa/demo.py` or in `__main__`):**
- `DEMO_QUESTIONS: list[str]` — exactly 5, chosen to exercise the paths:
  1. `"Who invented the telephone?"` (people, search)
  2. `"When did the Berlin Wall fall?"` (event, search)
  3. `"What is the speed of light?"` (science, search)
  4. `"What is the capital of New Zealand?"` (geography, search)
  5. A deliberately unanswerable-by-Wikipedia question that triggers the fallback path (FR-5).
- `def run_demo(*, anthropic_client, http_client) -> None` — for each question: print the question, stream the agent (thinking → searches → answer via `render_event`), starting each with **fresh** history (independent showcases).

**Tests (UT, stubbed agent):** `tests/test_demo.py`:
- `test_demo_runs_all`: `run_demo` with a stubbed `stream_turn` → invoked exactly 5 times (once per `DEMO_QUESTIONS`), no stdin read.
- `test_demo_question_count`: `len(DEMO_QUESTIONS) == 5` and the 5th has no `expected_facts` notion (it's the fallback showcase).

**Done when:** UT pass; `python -m wikiqa --demo` runs end-to-end against the live API (manual check).

## Feature done when
T4.1 passes; `python -m wikiqa --demo` showcases all 5 questions unattended, including one fallback.
