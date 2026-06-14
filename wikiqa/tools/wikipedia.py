"""Live Wikipedia retrieval via the MediaWiki API.

Exposes ``search_wikipedia(query, client)`` — the tool the agent calls. The
``httpx.Client`` is injected so tests can stub the network with
``httpx.MockTransport``.
"""
from __future__ import annotations

from urllib.parse import quote

import httpx

SEARCH_URL = "https://en.wikipedia.org/w/api.php"
SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
ARTICLE_URL = "https://en.wikipedia.org/wiki/{title}"
SUMMARY_MAX_CHARS = 1500
HTTP_TIMEOUT = 5.0  # seconds (NFR Performance)

# Wikipedia's API returns 403 without a descriptive User-Agent identifying the app.
# https://meta.wikimedia.org/wiki/User-Agent_policy
USER_AGENT = "wikiqa/0.1 (https://github.com/; Wikipedia QA CLI) httpx"
_HEADERS = {"User-Agent": USER_AGENT}


def _search_title(query: str, client: httpx.Client) -> str | None:
    """Return the best-matching article title, or None if there are no hits.

    Network errors propagate to the caller (search_wikipedia formats them).
    """
    resp = client.get(
        SEARCH_URL,
        params={
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": 1,
            "format": "json",
        },
        headers=_HEADERS,
    )
    resp.raise_for_status()
    results = resp.json()["query"]["search"]
    if not results:
        return None
    return results[0]["title"]


def _fetch_summary(title: str, client: httpx.Client) -> str:
    """Fetch a title's summary and format it for the model."""
    resp = client.get(SUMMARY_URL.format(title=quote(title)), headers=_HEADERS)
    resp.raise_for_status()
    extract = resp.json().get("extract", "")
    if len(extract) > SUMMARY_MAX_CHARS:
        extract = extract[:SUMMARY_MAX_CHARS]
    article = ARTICLE_URL.format(title=title.replace(" ", "_"))
    return f"Title: {title}\nURL: {article}\nSummary: {extract}"


def search_wikipedia(query: str, client: httpx.Client | None = None) -> str:
    """Search Wikipedia and return a formatted summary, or an error string.

    Never raises: network/timeout failures are returned as a string the model
    can reason about.
    """
    own_client = client is None
    if own_client:
        client = httpx.Client(timeout=HTTP_TIMEOUT)
    try:
        title = _search_title(query, client)
        if title is None:
            return f"No Wikipedia article found for: {query}"
        return _fetch_summary(title, client)
    except httpx.HTTPError as exc:
        return f"Wikipedia search failed: {exc}"
    finally:
        if own_client:
            client.close()
