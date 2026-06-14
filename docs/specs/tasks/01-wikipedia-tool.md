# Feature 1 — Wikipedia Tool

> Spec-in-code rule and test-level legend: see [../tasks.md](../tasks.md). Refs: [requirements.md](../requirements.md), [design.md](../design.md) §6–7.

**Module:** `wikiqa/tools/wikipedia.py`. Live MediaWiki retrieval behind `search_wikipedia`. The `httpx.Client` is injected so tests stub the network with `httpx.MockTransport`.

### Module constants
```python
SEARCH_URL = "https://en.wikipedia.org/w/api.php"
SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"  # title is urllib.parse.quote()'d
ARTICLE_URL = "https://en.wikipedia.org/wiki/{title}"                       # title spaces -> underscores
SUMMARY_MAX_CHARS = 1500
HTTP_TIMEOUT = 5.0  # seconds (NFR Performance)
```

### Upstream response shapes (what we parse)
Search (`GET SEARCH_URL?action=query&list=search&srsearch={q}&srlimit=1&format=json`):
```json
{"query": {"search": [{"title": "Alexander Graham Bell", "snippet": "..."}]}}
```
Summary (`GET SUMMARY_URL`):
```json
{"title": "Alexander Graham Bell", "extract": "Alexander Graham Bell (1847–1922) was a ..."}
```

---

## T1.1 — Title search

**Implements:** FR-2 (retrieval, step 1)

**Signature:** `def _search_title(query: str, client: httpx.Client) -> str | None`
**Behavior:**
1. `GET SEARCH_URL` with params `{"action":"query","list":"search","srsearch":query,"srlimit":1,"format":"json"}`.
2. `resp.raise_for_status()`.
3. `results = resp.json()["query"]["search"]`; return `results[0]["title"]` if non-empty, else `None`.
4. Do **not** catch network errors here — let `httpx.HTTPError` propagate (T1.3 formats it).

**Tests (UT)** — `tests/tools/test_wikipedia.py`, build `httpx.Client(transport=httpx.MockTransport(handler))`:
- `test_search_title_returns_first_hit`: handler returns the search JSON above → `_search_title("telephone inventor", c) == "Alexander Graham Bell"`.
- `test_search_title_no_results`: handler returns `{"query": {"search": []}}` → returns `None`.
- `test_search_title_propagates_http_error`: handler returns 500 → `pytest.raises(httpx.HTTPStatusError)`.
- Assert the request hit `SEARCH_URL` with `srsearch` == the query (inspect `request.url.params`).

**Done when:** the 3 tests pass.

---

## T1.2 — Summary fetch + format + truncation

**Implements:** FR-2 (retrieval, step 2); NFR Performance (5s timeout)

**Signature:** `def _fetch_summary(title: str, client: httpx.Client) -> str`
**Behavior:**
1. `GET SUMMARY_URL.format(title=quote(title))`; `raise_for_status()`.
2. `extract = resp.json().get("extract", "")`; if `len(extract) > SUMMARY_MAX_CHARS`, slice to `SUMMARY_MAX_CHARS`.
3. `article = ARTICLE_URL.format(title=title.replace(" ", "_"))`.
4. Return exactly:
   ```
   Title: {title}
   URL: {article}
   Summary: {extract}
   ```

**Tests (UT, MockTransport):**
- `test_fetch_summary_formats_block`: extract `"Foo was a thing."`, title `"Foo"` → returns `"Title: Foo\nURL: https://en.wikipedia.org/wiki/Foo\nSummary: Foo was a thing."`.
- `test_fetch_summary_truncates_to_1500`: extract of 2000 `"a"` chars → the `Summary:` body is exactly 1500 chars.
- `test_fetch_summary_url_underscores`: title `"Alexander Graham Bell"` → URL ends `/wiki/Alexander_Graham_Bell`.
- `test_fetch_summary_request_url_encoded`: title `"C++"` → request path contains `C%2B%2B`.

**Done when:** the 4 tests pass.

---

## T1.3 — `search_wikipedia` composition + error strings

**Implements:** FR-2, FR-3 (mechanics); NFR Availability

**Signature:** `def search_wikipedia(query: str, client: httpx.Client | None = None) -> str`
**Behavior:**
1. If `client is None`, create `httpx.Client(timeout=HTTP_TIMEOUT)` and close it in `finally`.
2. `title = _search_title(query, client)`; if `None` → return `f"No Wikipedia article found for: {query}"`.
3. Else return `_fetch_summary(title, client)`.
4. Wrap steps 2–3 in `try/except httpx.HTTPError as e: return f"Wikipedia search failed: {e}"`.

**Tests (UT, MockTransport):**
- `test_search_wikipedia_happy_path`: search hit + summary → returns the formatted three-line block (full string assertion).
- `test_search_wikipedia_no_article`: search returns empty → returns `"No Wikipedia article found for: blarghxyz"`.
- `test_search_wikipedia_network_error`: handler raises `httpx.ConnectError` → returns a string starting `"Wikipedia search failed:"`.
- `test_search_wikipedia_timeout`: handler raises `httpx.TimeoutException` → returns `"Wikipedia search failed:"` string (never raises).

**Done when:** the 4 tests pass and `search_wikipedia` never raises.

---

## T1.4 — Live integration test

**Implements:** C-3 (real retrieval works)

**Tests (IT)** — `tests/tools/test_wikipedia_live.py`, `@pytest.mark.integration`:
- `test_live_query`: `search_wikipedia("Alexander Graham Bell")` (real `httpx.Client`) returns a string starting `"Title: Alexander Graham Bell"` with a non-empty `Summary:` body.

**Done when:** `pytest -m integration` passes.

## Feature done when
T1.1–T1.4 pass; `search_wikipedia` returns the formatted block or one of the two exact error strings, never raises; live IT green.
