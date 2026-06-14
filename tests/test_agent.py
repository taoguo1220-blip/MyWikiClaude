import pytest

from conftest import Block, FakeAnthropic, Resp, text_resp, tool_resp
from wikiqa import agent
from wikiqa.prompts import SEARCH_TOOL, SYSTEM_PROMPT


@pytest.fixture
def stub_search(monkeypatch):
    calls = []

    def fake_search(query, client=None):
        calls.append(query)
        return f"Title: {query}\nURL: x\nSummary: about {query}"

    monkeypatch.setattr(agent, "search_wikipedia", fake_search)
    return calls


def boom_client(*a, **k):
    raise AssertionError("search_wikipedia should not be called")


# --- T2.2 single call ---

def test_direct_answer(monkeypatch):
    monkeypatch.setattr(agent, "search_wikipedia", boom_client)
    fake = FakeAnthropic(responses=[text_resp("Hello!")])
    messages = [{"role": "user", "content": "hi"}]
    out = agent.run_turn(messages, anthropic_client=fake, http_client=None)
    assert out == "Hello!"


def test_request_shape(stub_search):
    fake = FakeAnthropic(responses=[text_resp("ok")])
    messages = [{"role": "user", "content": "hi"}]
    agent.run_turn(messages, anthropic_client=fake, http_client=None)
    call = fake.calls[0]
    assert call["model"] == agent.QA_MODEL
    assert call["system"] == SYSTEM_PROMPT
    assert call["tools"] == [SEARCH_TOOL]
    assert call["thinking"] == agent.THINKING


# --- T2.3 tool-use loop ---

def test_single_search(stub_search):
    fake = FakeAnthropic(responses=[tool_resp("q"), text_resp("Answer. Source: Wikipedia – X")])
    messages = [{"role": "user", "content": "factual?"}]
    out = agent.run_turn(messages, anthropic_client=fake, http_client=None)
    assert out == "Answer. Source: Wikipedia – X"
    assert stub_search == ["q"]


def test_three_searches(stub_search):
    fake = FakeAnthropic(
        responses=[tool_resp("a", tool_id="t1"), tool_resp("b", tool_id="t2"),
                   tool_resp("c", tool_id="t3"), text_resp("final")]
    )
    messages = [{"role": "user", "content": "q"}]
    out = agent.run_turn(messages, anthropic_client=fake, http_client=None)
    assert out == "final"
    assert stub_search == ["a", "b", "c"]


def test_iteration_guard(stub_search):
    fake = FakeAnthropic(responses=[tool_resp(f"q{i}", tool_id=f"t{i}") for i in range(6)])
    messages = [{"role": "user", "content": "q"}]
    out = agent.run_turn(messages, anthropic_client=fake, http_client=None)
    assert len(fake.calls) <= agent.MAX_ITERATIONS
    assert isinstance(out, str)


def test_thinking_block_preserved(stub_search):
    tr = tool_resp("q")
    fake = FakeAnthropic(responses=[tr, text_resp("done")])
    messages = [{"role": "user", "content": "q"}]
    agent.run_turn(messages, anthropic_client=fake, http_client=None)
    assistant_turn = messages[1]
    assert assistant_turn["role"] == "assistant"
    assert assistant_turn["content"] is tr.content  # full content, unmodified
    assert any(b.type == "thinking" for b in assistant_turn["content"])


def test_tool_result_shape(stub_search):
    fake = FakeAnthropic(responses=[tool_resp("q", tool_id="t1"), text_resp("done")])
    messages = [{"role": "user", "content": "q"}]
    agent.run_turn(messages, anthropic_client=fake, http_client=None)
    tool_turn = messages[2]
    assert tool_turn["role"] == "user"
    assert tool_turn["content"][0]["type"] == "tool_result"
    assert tool_turn["content"][0]["tool_use_id"] == "t1"


# --- T2.4 fallback ---

def test_fallback_passthrough(stub_search):
    fallback = (
        "Wikipedia did not have a sufficient answer for this question "
        "(no relevant article found). Based on my training knowledge: it is X."
    )
    fake = FakeAnthropic(responses=[tool_resp("q"), text_resp(fallback)])
    messages = [{"role": "user", "content": "obscure?"}]
    out = agent.run_turn(messages, anthropic_client=fake, http_client=None)
    assert out.startswith("Wikipedia did not have a sufficient answer")
    assert stub_search == ["q"]  # search attempted first
