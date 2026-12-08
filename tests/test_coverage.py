import json

import pytest
from fastapi.testclient import TestClient

from factsfirst import coverage, server

RSS = """<rss><channel>
<item><title>AOC video</title><link>http://www.bing.com/news/apiclick.aspx?ref=x&amp;url=https%3a%2f%2fwww.foxnews.com%2fvideo%2f123&amp;c=1</link></item>
<item><title>AOC &amp; the Senate</title><link>http://www.bing.com/news/apiclick.aspx?ref=x&amp;url=https%3a%2f%2fwww.foxnews.com%2fpolitics%2faoc-senate&amp;c=1</link></item>
<item><title>Other</title><link>https://nypost.com/2026/12/08/aoc/</link></item>
</channel></rss>"""


def test_lean_and_outlet_from_url():
    assert coverage.lean("https://www.foxnews.com/politics/x") == "right"
    assert coverage.lean("https://amp.cnn.com/cnn/2026/x") == "left"
    assert coverage.lean("https://edition.cnn.com/x") == "left"
    assert coverage.lean("https://notcnn.com/x") is None
    assert coverage.outlet("https://www.bbc.com/news/articles/c1") == "BBC"
    assert coverage.outlet("https://example.org/a") == "example.org"


def test_parse_rss_unwraps_bing_links_and_skips_video_and_live_pages():
    assert coverage.parse_rss(RSS) == [
        {"title": "AOC & the Senate", "url": "https://www.foxnews.com/politics/aoc-senate"},
        {"title": "Other", "url": "https://nypost.com/2026/12/08/aoc/"},
    ]


def test_gather_takes_one_readable_article_per_lean_and_never_the_same_outlet():
    asked = []

    def get(url):
        asked.append(url)
        return RSS

    def fetch(url):
        return None if "foxnews" in url else {"title": "t", "text": "x" * 900, "url": url, "image": None}

    got = coverage.gather("AOC Senate run", "https://www.cnn.com/2026/aoc", get=get, fetch=fetch, pause=0)
    # Each lean's search returned the same two links: Fox is unreadable, so the Post is taken once.
    assert [(a["outlet"], a["lean"]) for a in got] == [("New York Post", "right")]
    # Left and centre each try three searches; right finds one at once.
    assert len(asked) == 7 and "site%3Acnn.com" not in asked[0]


def test_gather_retries_an_empty_search_feed():
    feeds = iter(["<rss></rss>", RSS, RSS, RSS, RSS, RSS, RSS, RSS, RSS])
    got = coverage.gather("q", "https://www.cnn.com/a", get=lambda u: next(feeds), fetch=lambda u: {"title": "t", "text": "x" * 900, "url": u, "image": None}, pause=0)
    assert ("Fox News", "right") in [(a["outlet"], a["lean"]) for a in got]


def test_compare_groups_claims_and_drops_other_events():
    this = {"title": "A", "text": "a", "url": "https://www.foxnews.com/a"}
    others = [
        {"title": "B", "text": "b", "url": "https://www.cnn.com/b", "outlet": "CNN", "lean": "left", "image": "i.jpg"},
        {"title": "C", "text": "c", "url": "https://www.bbc.com/c", "outlet": "BBC", "lean": "centre", "image": None},
    ]
    reply = json.dumps({
        "same_event": [{"article": 1, "same": True}, {"article": 2, "same": False}],
        "claims": [
            {"text": "She will run in 2028.", "articles": [0, 1]},
            {"text": "A poll had her ahead.", "articles": [0]},
            {"text": "Schumer endorsed no one.", "articles": [1]},
            {"text": "Only the other event.", "articles": [2]},
            {"text": "Cites nothing real.", "articles": [9]},
        ],
    })
    out = coverage.compare(this, others, call=lambda *a: reply)
    assert [a["outlet"] for a in out["articles"]] == ["CNN"]
    assert out["shared"] == ["She will run in 2028."]
    assert out["only_here"] == ["A poll had her ahead."]
    assert out["not_here"] == [{"text": "Schumer endorsed no one.", "sources": [{"outlet": "CNN", "lean": "left", "url": "https://www.cnn.com/b"}]}]


def test_compare_with_no_same_event_article_is_empty():
    this = {"title": "A", "text": "a", "url": "u"}
    others = [{"title": "B", "text": "b", "url": "https://www.cnn.com/b", "outlet": "CNN", "lean": "left", "image": None}]
    reply = json.dumps({"same_event": [{"article": 1, "same": False}], "claims": [{"text": "x", "articles": [0]}]})
    assert coverage.compare(this, others, call=lambda *a: reply)["articles"] == []


@pytest.fixture
def client(monkeypatch):
    server.app.state.local = object()
    server.app.state.highlighter = object()
    with TestClient(server.app) as c:
        yield c


def test_coverage_route_says_when_nothing_was_found(client, monkeypatch):
    monkeypatch.setattr(coverage, "gather", lambda *a, **k: [])
    body = client.post("/coverage", json={"title": "T", "text": "x", "url": "https://www.cnn.com/a"}).json()
    assert body["articles"] == [] and body["message"] == "No other coverage found."


def test_coverage_route_with_a_pasted_url_skips_search(client, monkeypatch):
    monkeypatch.setattr(coverage, "gather", lambda *a, **k: pytest.fail("searched"))
    monkeypatch.setattr(coverage, "fetch_article", lambda url: {"title": "B", "text": "b" * 900, "url": url, "image": None})
    monkeypatch.setattr(coverage, "compare", lambda this, others: {"articles": others, "shared": [], "only_here": [], "not_here": []})
    body = client.post("/coverage", json={"title": "T", "text": "x", "url": "https://www.cnn.com/a", "compare_url": "https://www.foxnews.com/b"}).json()
    assert [(a["outlet"], a["lean"]) for a in body["articles"]] == [("Fox News", "right")]


def test_coverage_route_reports_an_unreadable_pasted_url(client, monkeypatch):
    monkeypatch.setattr(coverage, "fetch_article", lambda url: None)
    body = client.post("/coverage", json={"title": "T", "text": "x", "url": "u", "compare_url": "https://www.foxnews.com/b"}).json()
    assert body["articles"] == [] and "could not read" in body["message"].lower()
