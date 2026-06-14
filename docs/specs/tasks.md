# Tasks — Index

> Execution plan for [requirements.md](requirements.md) + [design.md](design.md). **Do not start until requirements and design are approved.**

Tasks are split by **feature**, one file per feature under [tasks/](tasks/). Each feature file lists sub-day tasks with their tests.

## Spec-in-code rule (applies to every task)

Every task ships with its tests committed alongside the code, written **first** (TDD). Test levels per design §11:
- **UT** — unit; stubbed boundaries (`httpx.MockTransport` for Wikipedia, scripted fake client for Anthropic). The default `pytest` run.
- **IT** — integration; `@pytest.mark.integration`, live API.
- **E2E** — end-to-end; `@pytest.mark.e2e`, live everything.

Per-task definition of done: listed tests written first, watched fail, code makes them pass, full UT suite green, no stray network/API calls in UT.

## Features

| # | Feature | File | Depends on |
|---|---|---|---|
| 0 | Project scaffold | [tasks/00-scaffold.md](tasks/00-scaffold.md) | — |
| 1 | Wikipedia tool | [tasks/01-wikipedia-tool.md](tasks/01-wikipedia-tool.md) | 0 |
| 2 | Agent core | [tasks/02-agent-core.md](tasks/02-agent-core.md) | 1 |
| 3 | REPL & CLI | [tasks/03-repl-cli.md](tasks/03-repl-cli.md) | 2 |
| 4 | Demo mode | [tasks/04-demo.md](tasks/04-demo.md) | 2, 3 |
| 5 | Eval suite | [tasks/05-eval-suite.md](tasks/05-eval-suite.md) | 2 |
| 6 | Integration & docs | [tasks/06-integration-docs.md](tasks/06-integration-docs.md) | all |

## Execution order

0 → 1 → 2 → 3 → 4 → 5 → 6. Once features 1 and 2 exist, feature 5's pure scorer tasks can be built in parallel with feature 3.

## Definition of done (whole project)

All acceptance criteria in [requirements.md](requirements.md#acceptance-criteria) met; full UT suite green; `pytest -m integration` green; `--demo` and `--eval` run clean; README + rationale complete.
