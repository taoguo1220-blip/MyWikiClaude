from wikiqa.prompts import SEARCH_TOOL, SYSTEM_PROMPT


def test_system_prompt_contains_key_rules():
    for phrase in [
        "search_wikipedia",
        "BEFORE answering",
        "up to 3 times",
        "Source: Wikipedia",
        "Based on my training knowledge",
        "SUCCESSFUL previous Wikipedia search",  # reuse only successful searches
        "may have been temporary",               # retry after a failed fallback
    ]:
        assert phrase in SYSTEM_PROMPT


def test_tool_schema():
    assert SEARCH_TOOL["name"] == "search_wikipedia"
    assert SEARCH_TOOL["input_schema"]["required"] == ["query"]
    assert SEARCH_TOOL["input_schema"]["properties"]["query"]["type"] == "string"
