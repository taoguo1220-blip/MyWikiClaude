import httpx
import pytest

from wikiqa.tools import wikipedia
from wikiqa.tools.wikipedia import (
    SUMMARY_MAX_CHARS,
    _fetch_summary,
    _search_title,
    search_wikipedia,
)


def make_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def search_json(*titles):
    return {"query": {"search": [{"title": t} for t in titles]}}


# --- T1.1 _search_title ---

def test_search_title_returns_first_hit():
    captured = {}

    def handler(request):
        captured["url"] = request.url
        return httpx.Response(200, json=search_json("Alexander Graham Bell"))

    with make_client(handler) as c:
        assert _search_title("telephone inventor", c) == "Alexander Graham Bell"
    assert str(captured["url"]).startswith(wikipedia.SEARCH_URL)
    assert captured["url"].params["srsearch"] == "telephone inventor"


def test_search_title_no_results():
    def handler(request):
        return httpx.Response(200, json={"query": {"search": []}})

    with make_client(handler) as c:
        assert _search_title("blarghxyz", c) is None


def test_search_title_propagates_http_error():
    def handler(request):
        return httpx.Response(500, json={})

    with make_client(handler) as c:
        with pytest.raises(httpx.HTTPStatusError):
            _search_title("anything", c)


# --- T1.2 _fetch_summary ---

def summary_handler(extract):
    def handler(request):
        return httpx.Response(200, json={"extract": extract})

    return handler


def test_fetch_summary_formats_block():
    with make_client(summary_handler("Foo was a thing.")) as c:
        out = _fetch_summary("Foo", c)
    assert out == (
        "Title: Foo\n"
        "URL: https://en.wikipedia.org/wiki/Foo\n"
        "Summary: Foo was a thing."
    )


def test_fetch_summary_truncates_to_1500():
    with make_client(summary_handler("a" * 2000)) as c:
        out = _fetch_summary("Foo", c)
    body = out.split("Summary: ", 1)[1]
    assert len(body) == SUMMARY_MAX_CHARS


def test_fetch_summary_url_underscores():
    with make_client(summary_handler("x")) as c:
        out = _fetch_summary("Alexander Graham Bell", c)
    assert "URL: https://en.wikipedia.org/wiki/Alexander_Graham_Bell" in out


def test_fetch_summary_request_url_encoded():
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"extract": "x"})

    with make_client(handler) as c:
        _fetch_summary("C++", c)
    assert "C%2B%2B" in captured["url"]


# --- T1.3 search_wikipedia ---

def routed_handler(*, search=None, extract=None, raise_exc=None):
    def handler(request):
        if raise_exc is not None:
            raise raise_exc
        if "/w/api.php" in request.url.path:
            return httpx.Response(200, json=search)
        return httpx.Response(200, json={"extract": extract})

    return handler


def test_search_wikipedia_happy_path():
    handler = routed_handler(search=search_json("Telephone"), extract="A device.")
    with make_client(handler) as c:
        out = search_wikipedia("telephone", client=c)
    assert out == (
        "Title: Telephone\n"
        "URL: https://en.wikipedia.org/wiki/Telephone\n"
        "Summary: A device."
    )


def test_search_wikipedia_no_article():
    handler = routed_handler(search={"query": {"search": []}})
    with make_client(handler) as c:
        out = search_wikipedia("blarghxyz", client=c)
    assert out == "No Wikipedia article found for: blarghxyz"


def test_search_wikipedia_network_error():
    handler = routed_handler(raise_exc=httpx.ConnectError("boom"))
    with make_client(handler) as c:
        out = search_wikipedia("telephone", client=c)
    assert out.startswith("Wikipedia search failed:")


def test_search_wikipedia_timeout():
    handler = routed_handler(raise_exc=httpx.TimeoutException("slow"))
    with make_client(handler) as c:
        out = search_wikipedia("telephone", client=c)
    assert out.startswith("Wikipedia search failed:")
