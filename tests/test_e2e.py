import os

import pytest

pytestmark = pytest.mark.e2e


@pytest.mark.skipif(not os.getenv("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_telephone_question():
    import anthropic
    import httpx

    from wikiqa.agent import run_turn
    from wikiqa.eval.scorer import has_citation
    from wikiqa.tools.wikipedia import HTTP_TIMEOUT

    client = anthropic.Anthropic()
    http = httpx.Client(timeout=HTTP_TIMEOUT)
    try:
        messages = [{"role": "user", "content": "Who invented the telephone?"}]
        answer = run_turn(messages, anthropic_client=client, http_client=http)
    finally:
        http.close()

    assert "Bell" in answer
    assert has_citation(answer)
