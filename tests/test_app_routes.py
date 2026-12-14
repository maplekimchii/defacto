import pytest
from fastapi.testclient import TestClient

from factsfirst import coverage, feeds, history, lean, server


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DEFACTO_DATA", str(tmp_path))
    server.app.state.local = object()
    server.app.state.highlighter = object()
    with TestClient(server.app) as c:
        yield c


def BRIEF(arts):
    return {"headline": "H", "articles": [{"outlet": a["outlet"], "url": a["url"]} for a in arts], "sentences": []}


def outlets(body):
    return [a["outlet"] for a in body["articles"]]


def art(url):
    return {"title": "T " + url, "text": "x" * 900, "url": url, "image": None}


def test_brief_from_a_pasted_link_reads_it_and_searches_other_outlets(client, monkeypatch):
    monkeypatch.setattr(coverage, "fetch_article", art)
    monkeypatch.setattr(coverage, "gather", lambda query, own: [coverage.labelled(art("https://www.cnn.com/b"))])
    monkeypatch.setattr(coverage, "brief", BRIEF)
    body = client.post("/brief", json={"url": "https://www.foxnews.com/a"}).json()
    assert outlets(body) == ["Fox News", "CNN"]


def test_brief_from_a_story_reads_the_given_links_without_searching(client, monkeypatch):
    monkeypatch.setattr(coverage, "fetch_article", lambda url: None if "bbc" in url else art(url))
    monkeypatch.setattr(coverage, "gather", lambda *a: pytest.fail("searched"))
    monkeypatch.setattr(coverage, "brief", BRIEF)
    body = client.post("/brief", json={"urls": ["https://www.foxnews.com/a", "https://www.bbc.com/b", "https://www.cnn.com/c"]}).json()
    assert outlets(body) == ["Fox News", "CNN"]
    # The outlet whose article could not be read is still named, so the reader sees everyone covering the story.
    assert [(o["outlet"], o["lean"]) for o in body["others"]] == [("BBC", "centre")]


def test_brief_says_so_when_the_link_cannot_be_read(client, monkeypatch):
    monkeypatch.setattr(coverage, "fetch_article", lambda url: None)
    assert "could not read" in client.post("/brief", json={"url": "https://www.foxnews.com/a"}).json()["message"].lower()


def test_lean_route_reads_the_article_itself_when_given_only_a_link(client, monkeypatch):
    monkeypatch.setattr(coverage, "fetch_article", art)
    monkeypatch.setattr(lean, "estimate", lambda title, text: {"economic": -1, "social": None, "label": "left", "summary": title, "evidence": []})
    body = client.post("/lean", json={"url": "https://www.cnn.com/a"}).json()
    assert body["summary"] == "T https://www.cnn.com/a"
    assert history.entries()[0]["outlet"] == "CNN"


def test_feed_route_lists_stories_with_their_articles(client, monkeypatch):
    items = [{"title": "a", "url": "u1", "outlet": "CNN", "lean": "left", "summary": "", "at": 1},
             {"title": "b", "url": "u2", "outlet": "Fox News", "lean": "right", "summary": "", "at": 2}]
    monkeypatch.setattr(feeds, "feed", lambda: {"at": 5, "items": items, "stories": [{"title": "S", "items": [0, 1]}]})
    body = client.get("/feed").json()
    story = body["stories"][0]
    assert body["at"] == 5 and (story["title"], story["articles"], story["urls"], story["ready"]) == ("S", items, ["u1", "u2"], False)


def test_chart_route_gives_outlet_dots_and_the_reader_dot(client, monkeypatch):
    monkeypatch.setattr(feeds, "leans", lambda: {"u1": {"outlet": "CNN", "economic": -1, "social": -1}})
    history.record({"url": "https://www.foxnews.com/a", "title": "T", "economic": 1, "social": None, "label": "right"})
    body = client.get("/chart").json()
    none = dict.fromkeys(("economic", "social", "tilt", "loaded", "opinion", "local"))
    assert body["outlets"] == [{"outlet": "CNN", "lean": "left", "economic": -1, "social": -1, "tilt": -1, "loaded": None, "opinion": None, "local": None, "margin": none, "n": 1, "scored": 1, "choice": None}]
    assert body["reader"] == {"economic": 1, "social": None, "tilt": 1, "loaded": None, "opinion": None, "local": None, "margin": none, "n": 1, "scored": 1}
    assert body["articles"][0]["tilt"] == 1 and body["articles"][0]["lean"] == "right"  # each article the reader opened, for its own dot
    assert body["agreement"] == {"n": 0, "agree": 0, "opposite": 0} and client.get("/chart?kind=opinion").json()["outlets"] == []


def test_app_page_is_served_when_built_and_explains_itself_when_not(client, monkeypatch, tmp_path):
    (tmp_path / "app.html").write_text("<!doctype html><title>defacto</title>")
    monkeypatch.setattr(server, "APP_DIST", tmp_path)
    assert "defacto" in client.get("/app").text
    monkeypatch.setattr(server, "APP_DIST", tmp_path / "missing")
    r = client.get("/app")
    assert r.status_code == 503 and "npm run build" in r.text


def test_brief_from_a_link_prefers_the_feed_story_over_a_search(client, monkeypatch):
    monkeypatch.setattr(coverage, "fetch_article", art)
    monkeypatch.setattr(feeds, "story_for", lambda url: [{"url": "https://www.bbc.com/b", "outlet": "BBC"}])
    monkeypatch.setattr(coverage, "gather", lambda *a: pytest.fail("searched"))
    monkeypatch.setattr(coverage, "brief", BRIEF)
    assert outlets(client.post("/brief", json={"url": "https://www.foxnews.com/a"}).json()) == ["Fox News", "BBC"]


def test_posts_route_marks_each_post_and_asks_claude_once_per_text(client, monkeypatch):
    from factsfirst import rewrite

    asked = []

    def detect(texts, criteria="types"):
        asked.append(list(texts))
        return {i: [{"type": "loaded_wording", "quote": "radical", "start": t.find("radical"), "end": t.find("radical") + 7, "why": "", "neutral": None, "attributed_to": None}]
                for i, t in enumerate(texts) if "radical" in t}

    monkeypatch.setattr(rewrite, "detect", detect)
    server.POST_CACHE.clear()
    body = client.post("/posts", json={"texts": ["The radical left strikes again", "Nice weather today"]}).json()
    assert [[(m["text"], m["types"][0]["label"]) for m in marks] for marks in body["marks"]] == [[("radical", "Loaded wording")], []]
    client.post("/posts", json={"texts": ["Nice weather today", "A new post"]})
    assert asked == [["The radical left strikes again", "Nice weather today"], ["A new post"]]


def test_posts_route_fails_soft(client, monkeypatch):
    from factsfirst import rewrite

    monkeypatch.setattr(rewrite, "detect", lambda *a, **k: 1 / 0)
    server.POST_CACHE.clear()
    assert client.post("/posts", json={"texts": ["x"]}).json() == {"marks": [[]], "message": "Post scanning is unavailable right now."}


EST2 = {"economic": 1.0, "social": None, "label": "right", "summary": "s", "evidence": []}


def test_background_lean_runs_only_when_switched_on_for_known_outlets_and_once_per_article(client, monkeypatch):
    calls = []
    monkeypatch.setattr(lean, "estimate", lambda title, text: calls.append(title) or EST2)
    req = {"title": "T", "text": "x", "url": "https://www.cnn.com/a", "background": True}
    assert client.get("/settings").json() == {"background": True}
    client.post("/settings", json={"background": False})
    assert client.post("/lean", json=req).json() == {"skipped": "off"}
    client.post("/settings", json={"background": True})
    assert client.post("/lean", json={**req, "url": "https://myblog.example/a"}).json() == {"skipped": "unknown outlet"}
    assert client.post("/lean", json=req).json()["label"] == "right"
    assert client.post("/lean", json=req).json() == {"skipped": "already read"}
    assert calls == ["T"] and len(history.entries()) == 1


def test_brief_route_writes_a_story_once_and_serves_the_saved_copy_after(client, monkeypatch):
    calls = []
    monkeypatch.setattr(coverage, "fetch_article", lambda url: {"title": "T", "text": "x", "url": url, "image": None})
    monkeypatch.setattr(coverage, "brief", lambda arts: calls.append(1) or {"headline": "H", "articles": arts, "sentences": []})
    a = client.post("/brief", json={"urls": ["https://www.cnn.com/a", "https://www.bbc.com/b"]}).json()
    b = client.post("/brief", json={"urls": ["https://www.bbc.com/b", "https://www.cnn.com/a"]}).json()
    assert a == b and a["headline"] == "H" and len(calls) == 1


def test_served_route_keeps_each_headline_once_names_its_outlet_and_obeys_the_switch(client):
    post = lambda items: client.post("/served", json={"surface": "news.google.com", "items": items}).json()
    assert post([{"url": "https://www.cnn.com/a", "title": "A"}, {"outlet": "Fox News", "title": "B"}, {"url": "https://blog.example/x", "title": "C"}]) == {"kept": 2}
    assert post([{"url": "https://www.cnn.com/a", "title": "A"}]) == {"kept": 0}
    body = client.get("/served").json()
    assert body["surfaces"][0]["split"] == {"left": 1, "centre": 0, "right": 1}
    assert set(body) == {"surfaces", "published", "outlets", "opened"}
    client.post("/settings", json={"background": False})
    assert post([{"url": "https://www.cnn.com/z", "title": "Z"}]) == {"kept": 0}
    client.delete("/history")
    assert client.get("/served").json()["surfaces"] == []


def test_outlets_route_lists_domains_names_and_ratings(client):
    rows = client.get("/outlets").json()
    assert {"domain": "cnn.com", "name": "CNN", "lean": "left"} in rows


def test_slants_are_written_once_for_a_saved_brief_and_all_four_or_none(client, monkeypatch):
    sentences = [{"text": f"S{n}.", "sources": [0], "para": 0} for n in range(5)]
    feeds._save("briefs.json", {"u": {"headline": "H", "articles": [], "sentences": sentences}, "stub": {"headline": "H", "articles": [], "sentences": sentences[:2]}})
    assert client.post("/brief/slants", json={"url": "unknown"}).json() == {"slants": {}}
    assert client.post("/brief/slants", json={"url": "stub"}).json() == {"slants": {}}  # too short to reframe
    monkeypatch.setattr(coverage, "slant", lambda brief, side: None if side == "2" else {"headline": side, "paragraphs": ["p"], "loaded": [], "added": [], "left_out": []})
    assert client.post("/brief/slants", json={"url": "u"}).json() == {"slants": {}}  # one missing: none shown, none saved
    monkeypatch.setattr(coverage, "slant", lambda brief, side: {"headline": side, "paragraphs": ["p"], "loaded": [], "added": [], "left_out": []})
    assert sorted(client.post("/brief/slants", json={"url": "u"}).json()["slants"]) == ["-1", "-2", "1", "2"]
    monkeypatch.setattr(coverage, "slant", lambda *a: pytest.fail("written twice"))
    assert client.post("/brief/slants", json={"url": "u"}).json()["slants"]["-2"]["headline"] == "-2"
    assert client.post("/brief", json={"url": "u"}).json()["slants"]["1"]["paragraphs"] == ["p"]  # sent with the brief
    old = {"1": {"headline": "old", "paragraphs": ["p"], "loaded": []}}
    feeds._save("briefs.json", {"u": {"headline": "H", "articles": [], "sentences": sentences, "slants": old}})
    monkeypatch.setattr(coverage, "slant", lambda brief, side: None)
    assert client.post("/brief/slants", json={"url": "u"}).json() == {"slants": old}  # an older shape stays until it can be written again
    monkeypatch.setattr(coverage, "slant", lambda brief, side: {"headline": side, "paragraphs": ["p"], "loaded": [], "added": [], "left_out": []})
    assert "added" in client.post("/brief/slants", json={"url": "u"}).json()["slants"]["1"]


def test_wording_counts_flagged_and_non_factual_sentences_and_skips_quotes_and_short_texts():
    from factsfirst.engines import Labels

    flag = lambda own: [Labels(0.9 if "radical" in s else 0.1, "opinionated" if "radical" in s else "somewhat" if "close" in s else "factual") for s in own]
    text = "The radical plan passed. It costs two billion. The vote was close. Four members were absent. It starts in May.\n\"This radical plan is a disaster for every family in the country,\" she said."
    assert server.wording(text, flag) == {"loaded": 0.2, "opinion": 0.4}  # of five; the quoted sentence is the speaker's
    assert server.wording("Too short. To say.", flag) == {"loaded": None, "opinion": None}


def test_lean_of_an_article_already_scored_is_reused_and_joins_the_history(client, monkeypatch):
    monkeypatch.setattr(feeds, "leans", lambda: {"https://www.cnn.com/a": {"outlet": "CNN", "title": "T", "economic": -1, "social": -0.5, "label": "left", "loaded": 0.2, "opinion": 0.1, "local": None, "local_label": None}})
    monkeypatch.setattr(server.lean, "estimate", lambda *a: pytest.fail("estimated twice"))
    assert client.post("/lean", json={"url": "https://www.cnn.com/a#top"}).json() == {"summary": "", "economic": -1, "social": -0.5, "label": "left", "loaded": 0.2, "opinion": 0.1, "local": None, "local_label": None}
    assert [(e["url"], e["label"], e["title"]) for e in history.entries()] == [("https://www.cnn.com/a", "left", "T")]


def test_guess_gives_the_opening_of_a_clearly_leaning_article_with_outlet_names_hidden(client, monkeypatch):
    monkeypatch.setattr(feeds, "leans", lambda: {
        "https://www.foxnews.com/a": {"outlet": "Fox News", "title": "T", "economic": 1, "social": 1.5, "label": "right", "loaded": 0.2},
        "https://www.cnn.com/mild": {"outlet": "CNN", "title": "T", "economic": -0.5, "social": -0.6, "label": "left"},  # not clear enough to ask
        "https://www.bbc.com/a": {"outlet": "BBC", "title": "T", "economic": -1, "social": -1, "label": "left"},  # reads left at a centre-rated outlet: not a fair question
    })
    text = "By A Reporter\n" + "Fox News has learned the plan is a disaster. " * 5 + "\n" + "Second paragraph. " * 30 + "\nThird."
    monkeypatch.setattr(coverage, "fetch_article", lambda url: {"title": "Real title", "text": text, "url": url, "image": None})
    monkeypatch.setattr(server, "ARTICLES", {})
    got = client.get("/guess").json()
    assert (got["url"], got["outlet"], got["rating"], got["label"], got["tilt"], got["loaded"]) == ("https://www.foxnews.com/a", "Fox News", "right", "right", 1.25, 0.2)
    assert "Fox News" not in got["text"] and "Reporter" not in got["text"] and "Second paragraph." in got["text"] and "Third." not in got["text"] and len(got["text"]) <= 901
    assert client.get("/guess", params={"skip": "https://www.foxnews.com/a"}).json() == {"message": "No article to guess right now."}
