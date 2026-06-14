# Feature 0 — Project Scaffold

> Spec-in-code rule and test-level legend: see [../tasks.md](../tasks.md). Refs: [requirements.md](../requirements.md), [design.md](../design.md) §12–14.

## T0.1 — Project scaffold

**Implements:** FR-9, C-4

**Files to create:**

`requirements.txt`:
```
anthropic
httpx
python-dotenv
prompt_toolkit
rich
pytest
```

`pyproject.toml` (minimal):
```toml
[project]
name = "wikiqa"
version = "0.1.0"
requires-python = ">=3.10"

[tool.pytest.ini_options]
markers = [
    "integration: hits live MediaWiki API",
    "e2e: live everything (Anthropic + Wikipedia)",
]
addopts = "-m 'not integration and not e2e'"   # default run = UT only
```

`wikiqa/__init__.py`: `__version__ = "0.1.0"`
`wikiqa/__main__.py`: stub `def main(): ...` + `if __name__ == "__main__": main()` (real dispatch in T3.4).
`wikiqa/tools/__init__.py`, `wikiqa/eval/__init__.py`: empty.
`.env.example`:
```
ANTHROPIC_API_KEY=
# Optional overrides:
# QA_MODEL=claude-sonnet-4-6
# JUDGE_MODEL=claude-opus-4-8
```
`.gitignore`: `.venv/`, `.env`, `eval-results.json`, `__pycache__/`, `*.pyc`

**Tests (UT)** — `tests/test_smoke.py`:
- `test_package_imports`: `import wikiqa; assert wikiqa.__version__ == "0.1.0"`.
- `test_main_callable`: `from wikiqa.__main__ import main; assert callable(main)`.

**Done when:** in a fresh venv, `pip install -r requirements.txt` succeeds and `pytest` collects + passes the smoke tests (UT-only default, no network).

## Feature done when
T0.1 complete; `pytest` green on a clean checkout; `python -m wikiqa` runs the stub without error.
