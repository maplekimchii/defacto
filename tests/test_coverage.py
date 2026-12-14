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


def test_brief_keeps_same_event_articles_and_names_who_reported_each_sentence():
    arts = [
        {"title": "A", "text": "a", "url": "https://www.foxnews.com/a", "outlet": "Fox News", "lean": "right", "image": None},
        {"title": "B", "text": "b", "url": "https://www.cnn.com/b", "outlet": "CNN", "lean": "left", "image": None},
        {"title": "C", "text": "c", "url": "https://www.bbc.com/c", "outlet": "BBC", "lean": "centre", "image": None},
    ]
    reply = json.dumps({
        "headline": "Senator announces run",
        "same_event": [0, 1],
        "sentences": [
            {"text": "She will run in 2028.", "articles": [0, 1]},
            {"text": "A poll had her ahead.", "articles": [0, 2, 7]},
            {"text": "From the dropped article only.", "articles": [2]},
        ],
    })
    out = coverage.brief(arts, call=lambda *a: reply)
    assert out["headline"] == "Senator announces run"
    assert [a["outlet"] for a in out["articles"]] == ["Fox News", "CNN"]
    # `sources` index into out["articles"]; a sentence resting only on a dropped article is dropped.
    assert out["sentences"] == [
        {"text": "She will run in 2028.", "sources": [0, 1], "para": 0, "body": True},
        {"text": "A poll had her ahead.", "sources": [0], "para": 0, "body": False},
    ]


def test_brief_is_none_when_claude_declines():
    assert coverage.brief([{"title": "A", "text": "a", "url": "u", "outlet": "o", "lean": None}], call=lambda *a: None) is None


def test_brief_marks_where_paragraphs_start():
    arts = [{"title": "A", "text": "a", "url": "https://www.cnn.com/a", "outlet": "CNN", "lean": "left", "image": None}]
    reply = json.dumps({"headline": "H", "same_event": [0], "sentences": [
        {"text": "One.", "articles": [0], "new_paragraph": False},
        {"text": "Two.", "articles": [0], "new_paragraph": True},
    ]})
    assert [s["para"] for s in coverage.brief(arts, call=lambda *a: reply)["sentences"]] == [0, 1]


TWO = [
    {"title": "A", "text": "a", "url": "https://www.foxnews.com/a", "outlet": "Fox News", "lean": "right", "image": None},
    {"title": "B", "text": "b", "url": "https://www.cnn.com/b", "outlet": "CNN", "lean": "left", "image": None},
]


def test_brief_body_keeps_a_one_outlet_claim_only_when_the_sentence_names_that_outlet():
    reply = json.dumps({"headline": "H", "same_event": [0, 1], "sentences": [
        {"text": "Both say this.", "articles": [0, 1], "new_paragraph": False},
        {"text": "Fox News reported a detail.", "articles": [0], "new_paragraph": False},
        {"text": "An unattributed detail.", "articles": [1], "new_paragraph": False},
    ] + [{"text": f"More {i}.", "articles": [0, 1], "new_paragraph": False} for i in range(3)]})
    assert [s["body"] for s in coverage.brief(TWO, call=lambda *a: reply)["sentences"]][:3] == [True, True, False]


def test_brief_asks_again_once_when_several_outlets_yield_a_stub():
    short = json.dumps({"headline": "H", "same_event": [0, 1], "sentences": [{"text": "One.", "articles": [0, 1], "new_paragraph": False}]})
    full = json.dumps({"headline": "H", "same_event": [0, 1], "sentences": [{"text": f"S{i}.", "articles": [0, 1], "new_paragraph": False} for i in range(6)]})
    replies = [short, full]
    assert len(coverage.brief(TWO, call=lambda *a: replies.pop(0))["sentences"]) == 6
    replies = [short, short, full]
    assert len(coverage.brief(TWO, call=lambda *a: replies.pop(0))["sentences"]) == 1 and len(replies) == 1


def test_slant_numbers_the_body_and_reports_what_it_reworded_added_and_left_out():
    b = {"headline": "H", "sentences": [{"text": "A.", "sources": [0, 1], "para": 0, "body": True}, {"text": "Aside.", "sources": [0], "para": 0, "body": False},
                                        {"text": "B.", "sources": [0], "para": 1, "body": True}]}
    asked = []
    reply = json.dumps({"headline": "Regime does A", "paragraphs": ["The regime did A, as it did in 2019.", " "], "loaded": ["regime", "not there", "regime"],
                        "added": ["as it did in 2019", "made up"], "left_out": [2, 2, 9]})

    def call(system, messages, schema):
        asked.append((system, messages[0]["content"]))
        return reply

    out = coverage.slant(b, "-2", call=call)
    assert out == {"headline": "Regime does A", "paragraphs": ["The regime did A, as it did in 2019."], "loaded": ["regime"], "added": ["as it did in 2019"], "left_out": ["B."]}
    assert "strongly left-leaning" in asked[0][0] and asked[0][1] == "Headline: H\n\n[1] A.\n\n[2] B."  # the aside is not part of the article
    assert coverage.slant(b, "1", call=lambda *a: None) is None
    assert coverage.slanted({"slants": {"1": out}}) and not coverage.slanted({"slants": {"1": {"headline": "old shape"}}}) and not coverage.slanted({})


def test_clean_drops_promotion_lines_and_keeps_the_reporting():
    text = "The Senate voted 85-14.\nCLICK HERE TO DOWNLOAD THE FOX NEWS APP\nSENATE DEMOCRATS BLOCK GOP BILL\nSign up to get the Politics newsletter\n\"We will pass it,\" Thune said. NATO and the FBI agreed.\nUS\n"
    assert coverage.clean(text) == "The Senate voted 85-14.\n\"We will pass it,\" Thune said. NATO and the FBI agreed.\nUS"
    long = "Readers who subscribe to the plan, the senator said, " + "would pay more. " * 15
    assert coverage.clean(long) == long.strip()  # a long sentence that happens to say "subscribe" is reporting


def test_kind_is_opinion_by_address_title_or_the_share_of_opinion_sentences():
    assert coverage.kind("https://x.com/opinion/a") == "opinion" and coverage.kind("https://x.com/news/a", "Opinion: why") == "opinion"
    assert coverage.kind("https://x.com/article/a", "T", 0.6) == "opinion" and coverage.kind("https://x.com/article/opinionated-senator", "T", 0.2) == "news"


def test_standout_picks_among_the_facts_one_outlet_alone_reported():
    b = {"headline": "H", "articles": [{}, {}], "sentences": [{"text": "Both.", "sources": [0, 1]}, {"text": "Minor.", "sources": [0]}, {"text": "Major.", "sources": [1]}]}
    asked = []

    def call(system, messages, schema):
        asked.append(messages[0]["content"])
        return json.dumps({"pick": 2})

    assert coverage.standout(b, call=call) == 2 and asked == ["Headline: H\n\n[1] Minor.\n[2] Major."]
    assert coverage.standout(b, call=lambda *a: json.dumps({"pick": 7})) is None
    one = {**b, "sentences": b["sentences"][:2]}
    assert coverage.standout(one, call=lambda *a: pytest.fail("nothing to choose")) == 1
    assert coverage.standout({**b, "articles": [{}]}, call=lambda *a: pytest.fail("one article")) is None
