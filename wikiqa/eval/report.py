"""Eval reporting: JSON output + a rich summary table."""
from __future__ import annotations

import json
import os
from statistics import mean

METRIC_KEYS = ["pass_at_1", "pass_at_3", "consistent_at_3", "search_consistency", "capability_gap"]


def _question_dict(r) -> dict:
    return {
        "question": r.question,
        "expects_fallback": r.expects_fallback,
        "pass_at_1": r.pass_at_1,
        "pass_at_3": r.pass_at_3,
        "consistent_at_3": r.consistent_at_3,
        "search_consistency": r.search_consistency,
        "capability_gap": r.capability_gap,
        "runs": [
            {
                "searched": run.searched,
                "llm_score": run.llm_score,
                "composite": run.composite,
                "passed": run.passed,
                "answer": run.answer,
            }
            for run in r.runs
        ],
    }


def summarize(results) -> dict:
    if not results:
        agg = {k: 0.0 for k in METRIC_KEYS}
    else:
        agg = {
            "pass_at_1": round(mean(r.pass_at_1 for r in results), 4),
            "pass_at_3": round(mean(1.0 if r.pass_at_3 else 0.0 for r in results), 4),
            "consistent_at_3": round(mean(1.0 if r.consistent_at_3 else 0.0 for r in results), 4),
            "search_consistency": round(mean(1.0 if r.search_consistency else 0.0 for r in results), 4),
            "capability_gap": round(mean(r.capability_gap for r in results), 4),
        }
    return {"questions": [_question_dict(r) for r in results], "aggregate": agg}


def write_report(results, out_path) -> dict:
    """Write results to out_path atomically (temp + rename). Returns the dict."""
    data = summarize(results)
    tmp = f"{out_path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, out_path)
    return data


def render_table(results, console=None) -> None:
    from rich.console import Console
    from rich.table import Table

    console = console or Console()
    table = Table(title="Eval Results")
    for col in ("Question", "pass@1", "pass@3", "consistent@3", "search_cons"):
        table.add_column(col)
    for r in results:
        table.add_row(
            r.question[:45],
            f"{r.pass_at_1:.2f}",
            "✓" if r.pass_at_3 else "✗",
            "✓" if r.consistent_at_3 else "✗",
            "✓" if r.search_consistency else "✗",
        )
    agg = summarize(results)["aggregate"]
    table.add_row(
        "— AGGREGATE —",
        f"{agg['pass_at_1']:.2f}",
        f"{agg['pass_at_3']:.0%}",
        f"{agg['consistent_at_3']:.0%}",
        f"{agg['search_consistency']:.0%}",
    )
    console.print(table)
