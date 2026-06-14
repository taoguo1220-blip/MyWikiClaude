from wikiqa import demo


class SilentConsole:
    def print(self, *args, **kwargs):
        pass


def test_demo_runs_all(monkeypatch):
    calls = []

    def fake_stream(messages, **kwargs):
        calls.append(messages[0]["content"])
        yield ("done", "answer")

    monkeypatch.setattr(demo, "stream_turn", fake_stream)
    demo.run_demo(anthropic_client=object(), http_client=object(), console=SilentConsole())

    assert len(calls) == 5
    assert calls == demo.DEMO_QUESTIONS


def test_demo_question_count():
    assert len(demo.DEMO_QUESTIONS) == 5
