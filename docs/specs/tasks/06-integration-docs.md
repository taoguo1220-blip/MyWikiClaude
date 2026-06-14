# Feature 6 — Integration & Docs

> Spec-in-code rule and test-level legend: see [../tasks.md](../tasks.md). Refs: [requirements.md](../requirements.md) §Acceptance.

## T6.1 — End-to-end check

**Implements:** Acceptance criteria

**Tests (E2E)** — `tests/test_e2e.py`, `@pytest.mark.e2e`, skip if `ANTHROPIC_API_KEY` unset:
- `test_telephone_question`: build a real `anthropic.Anthropic()` + `httpx.Client`, run one turn for `"Who invented the telephone?"`, assert the answer contains `"Bell"` and `has_citation(answer)` is true (reuse `wikiqa.eval.scorer.has_citation`).

**Done when:** `pytest -m e2e` passes with real keys.

## T6.2 — README

**Implements:** C-1, C-4

**Code:** `README.md` with sections:
- **What it is** — one-paragraph summary.
- **Setup** — the exact block from design §14 (venv → `pip install` → `.env`).
- **Usage** — `python -m wikiqa` (REPL), `--demo`, `--eval`; mention `Esc` to interrupt, `reset`/`quit`.
- **Models** — states `claude-sonnet-4-6` (QA) and `claude-opus-4-8` (judge), and the `QA_MODEL`/`JUDGE_MODEL` overrides (satisfies C-1).
- **Testing** — `pytest` (UT), `pytest -m integration`, `pytest -m e2e`.

**Done when:** following the README from a clean clone reaches a working `--demo` (checked against requirements §Acceptance).

## T6.3 — Rationale

**Implements:** deliverable 3

**Code:** `docs/rationale.md` — fill the six sections (prompt approach, eval design, successes/failures, key iterations, extensions, time spent) using **actual** numbers from an `--eval` run.

**Done when:** all six sections written from real eval output.

## Feature done when
T6.1–T6.3 complete; `pytest -m e2e` green; README + rationale ready for submission.
