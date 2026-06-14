import httpx
import pytest

from wikiqa.tools.wikipedia import HTTP_TIMEOUT, search_wikipedia


@pytest.mark.integration
def test_live_query():
    with httpx.Client(timeout=HTTP_TIMEOUT) as c:
        out = search_wikipedia("Alexander Graham Bell", client=c)
    assert out.startswith("Title: Alexander Graham Bell")
    body = out.split("Summary: ", 1)[1]
    assert len(body.strip()) > 0
