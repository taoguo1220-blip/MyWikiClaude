import pytest

from wikiqa import __main__


def test_dispatch_repl(monkeypatch):
    called = []
    monkeypatch.setattr(__main__, "run_repl", lambda: called.append("repl"))
    __main__.main([])
    assert called == ["repl"]


def test_dispatch_demo(monkeypatch):
    called = []
    monkeypatch.setattr(__main__, "run_demo", lambda: called.append("demo"))
    __main__.main(["--demo"])
    assert called == ["demo"]


def test_dispatch_eval(monkeypatch):
    called = []
    monkeypatch.setattr(__main__, "run_eval", lambda: called.append("eval"))
    __main__.main(["--eval"])
    assert called == ["eval"]


def test_demo_eval_mutually_exclusive():
    with pytest.raises(SystemExit):
        __main__.main(["--demo", "--eval"])
