import pytest

from conftest import (
    FakeAnthropic,
    FakeStream,
    text_event,
    text_resp,
    thinking_event,
    tool_resp,
)
from wikiqa import agent


@pytest.fixture
def stub_search(monkeypatch):
    def fake_search(query, client=None):
        return f"Title: {query}\nURL: x\nSummary: about {query}"

    monkeypatch.setattr(agent, "search_wikipedia", fake_search)


def test_stream_emits_thinking_then_answer(stub_search):
    stream = FakeStream(
        [thinking_event("th"), text_event("ans")], final=text_resp("ans")
    )
    fake = FakeAnthropic(streams=[stream])
    messages = [{"role": "user", "content": "hi"}]
    events = list(agent.stream_turn(messages, anthropic_client=fake, http_client=None))
    kinds = [e[0] for e in events]
    assert kinds.index("thinking") < kinds.index("answer")
    assert ("thinking", "th") in events
    assert ("answer", "ans") in events
    assert events[-1] == ("done", "ans")


def test_stream_search_event(stub_search):
    streams = [
        FakeStream([thinking_event("t")], final=tool_resp("q")),
        FakeStream([text_event("done")], final=text_resp("done")),
    ]
    fake = FakeAnthropic(streams=streams)
    messages = [{"role": "user", "content": "factual?"}]
    events = list(agent.stream_turn(messages, anthropic_client=fake, http_client=None))
    assert ("search", "q") in events
    assert events[-1] == ("done", "done")


def test_stream_final_matches_nonstream(stub_search):
    # Non-streaming path
    fake_create = FakeAnthropic(responses=[tool_resp("q"), text_resp("answer")])
    msgs_create = [{"role": "user", "content": "factual?"}]
    out_create = agent.run_turn(
        msgs_create, anthropic_client=fake_create, http_client=None
    )

    # Streaming path with equivalent scripted content
    fake_stream = FakeAnthropic(
        streams=[
            FakeStream([text_event("x")], final=tool_resp("q")),
            FakeStream([text_event("answer")], final=text_resp("answer")),
        ]
    )
    msgs_stream = [{"role": "user", "content": "factual?"}]
    events = list(
        agent.stream_turn(msgs_stream, anthropic_client=fake_stream, http_client=None)
    )
    out_stream = events[-1][1]

    assert out_stream == out_create == "answer"
    assert msgs_stream == msgs_create
