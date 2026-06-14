import io
import json

from rich.console import Console

from wikiqa.eval.report import METRIC_KEYS, render_table, summarize, write_report
from wikiqa.eval.scorer import QuestionResult, RunResult


def make_result(question, pass_at_1, pass3, cons3, search_cons, gap):
    runs = [RunResult("ans", True, 5, pass_at_1, pass3)]
    return QuestionResult(question, False, runs, pass_at_1, pass3, cons3, search_cons, gap)


def test_json_shape(tmp_path):
    results = [
        make_result("q1", 1.0, True, True, True, 0),
        make_result("q2", 0.0, False, False, True, 0),
    ]
    out = tmp_path / "eval-results.json"
    data = write_report(results, str(out))
    assert len(data["questions"]) == 2
    assert set(data["aggregate"].keys()) == set(METRIC_KEYS)
    on_disk = json.loads(out.read_text(encoding="utf-8"))
    assert on_disk == data


def test_aggregate_means():
    results = [
        make_result("q1", 1.0, True, True, True, 0),
        make_result("q2", 0.0, False, False, False, 1),
    ]
    agg = summarize(results)["aggregate"]
    assert agg["pass_at_1"] == 0.5
    assert agg["pass_at_3"] == 0.5
    assert agg["consistent_at_3"] == 0.5
    assert agg["search_consistency"] == 0.5
    assert agg["capability_gap"] == 0.5


def test_table_renders():
    results = [make_result("q1", 1.0, True, True, True, 0)]
    console = Console(file=io.StringIO())
    render_table(results, console=console)  # must not raise
    assert "Eval Results" in console.file.getvalue()
