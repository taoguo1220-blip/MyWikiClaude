# Feature 2 — Agent Core

> Spec-in-code rule and test-level legend: see [../tasks.md](../tasks.md). Refs: [requirements.md](../requirements.md), [design.md](../design.md) §4–5, §8.

**Modules:** `wikiqa/prompts.py`, `wikiqa/agent.py`. The Claude tool-use loop. Unit tests drive a **fake Anthropic client** (no live API).

### Constants
```python
QA_MODEL = os.getenv("QA_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 8192
MAX_ITERATIONS = 5
THINKING = {"type": "adaptive", "display": "summarized"}
```

### Fake Anthropic client (test helper — `tests/conftest.py`)
Minimal stand-ins for the SDK shapes the agent reads:
```python
@dataclass
class Block:                      # text | tool_use | thinking
    type: str
    text: str = ""               # for text
    thinking: str = ""           # for thinking
    name: str = ""               # for tool_use
    input: dict = field(default_factory=dict)
    id: str = ""

@dataclass
class Resp:
    content: list                 # list[Block]
    stop_reason: str              # "tool_use" | "end_turn"

class FakeAnthropic:
    def __init__(self, responses): self._responses = list(responses); self.calls = []
    class _M:
        def __init__(self, outer): self._o = outer
        def create(self, **kw):
            self._o.calls.append(kw)
            return self._o._responses.pop(0)
    @property
    def messages(self): return FakeAnthropic._M(self)
```

---

## T2.1 — Prompts + tool definition

**Implements:** FR-2, FR-4, FR-5 (encoded), Search Decision Policy

**Code (`wikiqa/prompts.py`):**
- `SYSTEM_PROMPT: str` — verbatim the block in design §5.
- `SEARCH_TOOL: dict`:
  ```python
  {"name": "search_wikipedia",
   "description": "Search Wikipedia for information about a topic and return a summary of the most relevant article. Use this before answering factual questions. If the first result is not relevant, search again with a more specific query.",
   "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}
  ```

**Tests (UT)** — `tests/test_prompts.py`:
- `SYSTEM_PROMPT` contains each of: `"search_wikipedia"`, `"BEFORE answering"`, `"up to 3 times"`, `"Source: Wikipedia"`, `"Based on my training knowledge"`, `"already in context"`.
- `SEARCH_TOOL["name"] == "search_wikipedia"`; `SEARCH_TOOL["input_schema"]["required"] == ["query"]`.

**Done when:** UT pass.

---

## T2.2 — Single-call agent (no tool use)

**Implements:** FR-1; `QA_MODEL`

**Signature:** `def run_turn(messages: list[dict], *, anthropic_client, http_client, qa_model: str = QA_MODEL) -> str`
**Behavior (this task: no-tool path only):**
1. `resp = anthropic_client.messages.create(model=qa_model, max_tokens=MAX_TOKENS, system=SYSTEM_PROMPT, tools=[SEARCH_TOOL], thinking=THINKING, messages=messages)`.
2. `messages.append({"role": "assistant", "content": resp.content})`.
3. If `resp.stop_reason != "tool_use"`: return `"".join(b.text for b in resp.content if b.type == "text")`.

**Tests (UT, FakeAnthropic):** `tests/test_agent.py`:
- `test_direct_answer`: one `Resp([Block("text", text="Hello!")], "end_turn")` → `run_turn` returns `"Hello!"`; no `search_wikipedia` call (inject an `http_client` that fails if used).
- `test_request_shape`: assert `fake.calls[0]` has `model == qa_model`, `system == SYSTEM_PROMPT`, `tools == [SEARCH_TOOL]`, `thinking == THINKING`.

**Done when:** UT pass.

---

## T2.3 — Tool-use loop

**Implements:** FR-2, FR-3; thinking-block retention

**Behavior (extend `run_turn`):** loop up to `MAX_ITERATIONS`:
- After step 2 above, if `resp.stop_reason == "tool_use"`: for each `Block` with `type=="tool_use"`, call `search_wikipedia(b.input["query"], http_client)`, collect `{"type":"tool_result","tool_use_id":b.id,"content":result}`; append `{"role":"user","content":[...results]}`; continue.
- If the loop reaches `MAX_ITERATIONS` without a non-tool stop, return the text of the last response (guard against infinite loops).

**Tests (UT, FakeAnthropic + stub `search_wikipedia`):**
- `test_single_search`: responses = [`Resp([Block("thinking",thinking="..."), Block("tool_use",name="search_wikipedia",input={"query":"q"},id="t1")], "tool_use")`, `Resp([Block("text",text="Answer. Source: Wikipedia – X")], "end_turn")`] → returns the answer; `search_wikipedia` called once with `"q"`.
- `test_three_searches`: 3 tool_use responses then a text response → 3 search calls, returns final answer.
- `test_iteration_guard`: 6 consecutive tool_use responses → at most `MAX_ITERATIONS` create calls; returns without raising.
- `test_thinking_block_preserved`: after a tool_use turn, `messages` contains an assistant entry whose `content` is the exact `resp.content` list (thinking block included, unmodified — assert identity/value equality).
- `test_tool_result_shape`: the appended user turn has `content[0]["type"]=="tool_result"` and `tool_use_id=="t1"`.

**Done when:** UT pass.

---

## T2.4 — Fallback path

**Implements:** FR-5

**Behavior:** none beyond pass-through — the model emits the fallback text per the system prompt; `run_turn` returns it unchanged.

**Tests (UT, FakeAnthropic):**
- `test_fallback_passthrough`: responses = [tool_use (1 search), `Resp([Block("text", text="Wikipedia did not have a sufficient answer for this question (no relevant article found). Based on my training knowledge: ...")], "end_turn")`] → search attempted first; returned text starts with `"Wikipedia did not have a sufficient answer"`.

**Done when:** UT pass.

---

## T2.5 — Streaming in the agent

**Implements:** FR-11, FR-12

**Signature:** `def stream_turn(messages, *, anthropic_client, http_client, qa_model=QA_MODEL) -> Iterator[Event]` where `Event` is `("thinking", str) | ("answer", str) | ("search", query) | ("done", final_text)`.
**Behavior:** uses `anthropic_client.messages.stream(...)`; for each SDK stream event, yield `("thinking", delta)` on `thinking_delta` and `("answer", delta)` on `text_delta`; after the stream, call `stream.get_final_message()`, run the same tool-loop logic as T2.3 (yielding `("search", query)` per search), and finally yield `("done", final_text)`. History is updated identically to `run_turn`.

**Tests (UT, fake stream):** `tests/test_agent_stream.py` — a fake `messages.stream()` context manager yielding scripted delta events and returning a scripted final message:
- `test_stream_emits_thinking_then_answer`: deltas → yields `("thinking", ...)` events before `("answer", ...)` events.
- `test_stream_final_matches_nonstream`: same scripted content via `stream_turn` and `run_turn` → identical final answer text and identical resulting `messages`.
- `test_stream_search_event`: a tool_use round yields a `("search", "q")` event.

**Done when:** UT pass.

## Feature done when
T2.1–T2.5 pass: direct answers, 1–3 search loop, 5-step guard, fallback pass-through, thinking-block retention, and streaming deltas — all under FakeAnthropic, no live API.
