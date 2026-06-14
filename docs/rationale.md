# Design Rationale — Wikipedia QA System

> **Status note:** Sections 1, 2, 5, and 6 are complete. Sections 3 and 4 require a live `python -m wikiqa --eval` run (needs `ANTHROPIC_API_KEY`), which was not available during the autonomous build — they contain the analysis framework and the exact commands to populate them. Run the eval, then fill the marked blanks from `eval-results.json`.

## 1. Prompt engineering approach and choices

The system prompt ([wikiqa/prompts.py](../wikiqa/prompts.py)) encodes a **search-first policy** with a small number of explicit, prescriptive rules. Key choices:

- **"Call search_wikipedia BEFORE answering" for factual questions.** Even when the model likely knows the answer, retrieval gives an authoritative, *citable* source and a visible trace that the answer is grounded. The cost (one extra round-trip) is acceptable for a QA tool where trust matters.
- **Up to 3 searches with refinement.** A single search often lands on a disambiguation page or an off-topic article. Three attempts let the model recover by re-querying, without risking runaway loops (the agent also enforces a hard 5-iteration guard in code).
- **Context reuse rule.** In a multi-turn session, the model is told to reuse a prior search already in context instead of re-searching the same topic — this makes follow-ups ("What else did he invent?") fast and cheap.
- **Mandatory citation.** "Source: Wikipedia – <article>" makes grounding auditable and is one of the scored eval dimensions.
- **Explicit fallback contract.** When Wikipedia can't answer, the model must prefix its reply with "Wikipedia did not have a sufficient answer … Based on my training knowledge:" — making the provenance switch unmistakable to the user and machine-checkable in the eval.

The **tool description** is treated as a second prompt surface: it states *when* to use the tool and *how to recover* from a poor result, reinforcing the system prompt at the point of decision.

The agent uses **adaptive thinking with summarized display** so the REPL can stream the model's reasoning to the user before the answer (a transparency feature), while keeping the raw chain-of-thought handling compliant with the API (thinking blocks are passed back unchanged across the tool-use loop).

## 2. Eval suite design — dimensions and why

The eval measures two *orthogonal* properties, because "is the answer good?" and "is it good every time?" are different questions:

**Quality (per answer).** Two scoring paths:
- *Wikipedia path* (16 questions): factual coverage 40% (keyword match vs. expected facts), search utilization 20%, LLM-judge quality 30% (an independent **Opus** judge rating relevance/accuracy/clarity 1–5), citation present 10%. Pass ≥ 0.70.
- *Fallback path* (4 questions Wikipedia can't answer): search-attempted 40%, failure-acknowledged 40%, fallback-labelled 20%. **The factual accuracy of the training-knowledge answer is deliberately not scored** — evaluating open-ended LLM knowledge is a different problem and out of scope. We score whether the system *behaves correctly* when it can't ground an answer.

**Reliability (across 3 runs).** Each question runs 3× under default sampling:
- `pass@1` — single-attempt quality.
- `pass@3` (capability) — correct at least once: the upper bound of what the system *can* do.
- `consistent@3` (reliability) — correct all three times: whether it does so dependably.
- `search_consistency` — whether it made the same search decision each time, isolating retrieval variance from generation variance.

The **gap** between `pass@3` and `consistent@3` is the actionable signal: a large gap means "knows it but isn't reliable" (a prompt/generation problem), while both being low means "retrieval or prompt problem."

**Why an independent judge.** Using the QA model to grade its own answers invites self-preference bias, so the judge is a separate, more capable model (Opus 4.8 vs. the Sonnet subject). The subject and eval-subject share one env var (`QA_MODEL`) so the eval can never silently measure a model you don't ship.

## 3. Where the system succeeds and where it fails  *(populate from a live eval run)*

Run `python -m wikiqa --eval`, then summarize from `eval-results.json`:

- Aggregate `pass@1` / `pass@3` / `consistent@3` / `search_consistency`: _____
- Categories that scored highest / lowest (people / events / science / geography): _____
- Fallback path behavior score: _____ (did it reliably attempt search, acknowledge failure, and label the fallback?)
- Specific failure cases observed (e.g. ambiguous queries, facts not in the article summary, citation omitted): _____

Anticipated failure modes to look for: questions whose answer isn't in the lead-section *summary* the tool returns (the REST summary is short by design); facts requiring multiple articles; the `H2O`/subscript formatting in the water question; and any case where the model answers without citing.

## 4. Key iterations based on eval results  *(populate after first eval run)*

One iteration already happened during the build: the **live integration test caught a Wikipedia 403** — the MediaWiki API rejects requests without a descriptive `User-Agent`. Fixed by adding one ([wikiqa/tools/wikipedia.py](../wikiqa/tools/wikipedia.py)). This is exactly the kind of issue unit tests with a mocked transport would miss, which is why the integration test exists.

Further iterations to record after running the eval: prompt tweaks driven by the `pass@3` vs `consistent@3` gap, expected-fact adjustments where the scoring was too strict/loose, and any judge-rubric refinements.

## 5. How I'd extend this with more time

- **Model cascade** (currently out of scope): route easy questions to Haiku, hard ones to Opus, using the eval to validate the quality/cost tradeoff. The env-var model config is the seam for this.
- **Parallel eval** to cut wall-clock time (currently sequential).
- **Richer retrieval**: full-article sections instead of just the lead summary; multi-article synthesis; a local index for offline/repeatable eval.
- **Larger, stratified eval set** with difficulty tiers and adversarial/ambiguous questions; human spot-checks to calibrate the LLM judge.
- **Cross-session memory** and context management if sessions ever grow long enough to matter (today there is ~500 rounds of headroom, so it's unnecessary).

## 6. Approximately how long I spent

- Design / spec iteration (requirements, design, per-feature tasks): the bulk of the effort, done collaboratively before any code.
- Implementation: 6 features, TDD, ~70 unit tests + integration + e2e, completed in one autonomous build session.
- (Replace with your actual wall-clock figure for submission.)
