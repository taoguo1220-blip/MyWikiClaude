"""Shared test helpers: minimal stand-ins for the Anthropic SDK shapes."""
from dataclasses import dataclass, field


@dataclass
class Block:
    """Mimics an Anthropic content block (text | tool_use | thinking)."""

    type: str
    text: str = ""
    thinking: str = ""
    name: str = ""
    input: dict = field(default_factory=dict)
    id: str = ""


@dataclass
class Resp:
    """Mimics an Anthropic Message."""

    content: list
    stop_reason: str


@dataclass
class Delta:
    type: str
    text: str = ""
    thinking: str = ""


@dataclass
class StreamEvent:
    type: str
    delta: Delta | None = None


def text_event(s):
    return StreamEvent("content_block_delta", Delta("text_delta", text=s))


def thinking_event(s):
    return StreamEvent("content_block_delta", Delta("thinking_delta", thinking=s))


class FakeStream:
    def __init__(self, events, final):
        self._events = events
        self._final = final

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(self._events)

    def get_final_message(self):
        return self._final


class _Messages:
    def __init__(self, outer):
        self._o = outer

    def create(self, **kw):
        self._o.calls.append(kw)
        return self._o._responses.pop(0)

    def stream(self, **kw):
        self._o.calls.append(kw)
        return self._o._streams.pop(0)


class FakeAnthropic:
    """Scripted Anthropic client. Pop responses (create) or streams (stream)."""

    def __init__(self, responses=None, streams=None):
        self._responses = list(responses or [])
        self._streams = list(streams or [])
        self.calls = []

    @property
    def messages(self):
        return _Messages(self)


def text_resp(s):
    return Resp([Block("text", text=s)], "end_turn")


def tool_resp(query, *, tool_id="t1", thinking="reasoning"):
    return Resp(
        [
            Block("thinking", thinking=thinking),
            Block("tool_use", name="search_wikipedia", input={"query": query}, id=tool_id),
        ],
        "tool_use",
    )
