import pytest
from fastapi.testclient import TestClient

from factsfirst import server
from factsfirst.engines import Labels
from factsfirst.highlight import LoadedWord
from factsfirst.server import disagreements


class StubEngine:
    def classify(self, sentences):
        return [Labels(0.9 if "reckless" in s else 0.1, "opinionated" if "reckless" in s else "factual") for s in sentences]


class StubHighlighter:
    def loaded_words(self, text, top_k=3):
        i = text.find("reckless")
        return [LoadedWord("reckless", i, i + 8, 0.4)] if i >= 0 else []


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    server.app.state.local = StubEngine()
    server.app.state.highlighter = StubHighlighter()
    with TestClient(server.app) as c:
        yield c


def test_analyze_returns_labelled_sentences(client):
    r = client.post("/analyze", json={"title": "T", "text": "One fact here. A reckless claim.", "engine": "local"})
    body = r.json()
    assert r.status_code == 200 and len(body["sentences"]) == 2
    assert body["claims"] is None and body["headline"]["neutral"] is None
    assert body["sentences"][1]["loaded"][0]["word"] == "reckless"
    assert body["sentences"][0]["loaded"] == []


def test_analyze_rejects_empty_text(client):
    r = client.post("/analyze", json={"title": "T", "text": "   ", "engine": "local"})
    assert r.status_code == 400 and r.json()["detail"] == "no sentences"


def test_analyze_truncates_long_articles(client):
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    body = client.post("/analyze", json={"title": "T", "text": text, "engine": "local"}).json()
    assert len(body["sentences"]) == 150 and body["truncated"] is True


def test_jev_without_key_is_503(client, monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    r = client.post("/analyze", json={"title": "T", "text": "A thing. B thing.", "engine": "jev"})
    assert r.status_code == 503


def test_rewrite_neutral_words_merge_into_loaded(client, monkeypatch):
    from factsfirst.rewrite import Rewrite

    monkeypatch.setattr(server, "rewrite", lambda *a: Rewrite("Neutral T", [{"text": "c", "source_ids": [1]}], {1: {"reckless": "risky"}}))
    body = client.post("/analyze", json={"title": "T", "text": "One fact here. A reckless claim.", "engine": "local"}).json()
    assert body["headline"]["neutral"] == "Neutral T"
    assert body["sentences"][1]["loaded"][0]["neutral"] == "risky"
    assert body["disagreements"] == [1]


def test_health(client):
    assert client.get("/health").json()["ok"] is True


def test_disagreements():
    sents = [{"id": 0, "biased_prob": 0.9}, {"id": 1, "biased_prob": 0.2}]
    assert disagreements(sents, [{"text": "x", "source_ids": [0, 1]}]) == [0]
    assert disagreements(sents, None) == []


def test_line_breaks_end_sentences():
    from factsfirst.server import split_sentences

    text = "Council fight over budget\nThe mayor slammed the plan. It passed.\n\nSmall caption"
    assert split_sentences(text) == ["Council fight over budget", "The mayor slammed the plan.", "It passed.", "Small caption"]


def test_llm_failure_keeps_classifier_result(client, monkeypatch):
    def boom(*a):
        raise RuntimeError("529 overloaded")

    monkeypatch.setattr(server, "rewrite", boom)
    r = client.post("/analyze", json={"title": "T", "text": "The senator slammed the reckless bill. It passed.", "engine": "local"})
    assert r.status_code == 200
    assert r.json()["claims"] is None


def test_news_titles_do_not_end_sentences():
    from factsfirst.server import split_sentences

    text = "Rep. Smith and Gov. Lee agreed with Sen. Warren, D-Mass. Lt. Gov. Ray and Atty. Gen. Bo did not."
    assert split_sentences(text) == ["Rep. Smith and Gov. Lee agreed with Sen. Warren, D-Mass.", "Lt. Gov. Ray and Atty. Gen. Bo did not."]


def test_ai_bias_tags_and_ai_only_sentences(client, monkeypatch):
    from factsfirst.rewrite import Rewrite

    text = "The senator slammed the reckless bill. Critics secretly want the bill to fail."
    monkeypatch.setattr(
        server, "rewrite",
        lambda *a: Rewrite("H", [], {0: {"reckless": "risky"}}, {1: [{"type": "mind_reading", "quote": "secretly want", "start": 8, "end": 21, "why": "w", "neutral": None, "attributed_to": None}]}),
    )
    body = client.post("/analyze", json={"title": "T", "text": text, "engine": "local"}).json()
    assert body["sentences"][1]["bias"][0] | {"start": 0, "end": 0} == {"type": "mind_reading", "label": "Mind reading", "quote": "secretly want", "start": 0, "end": 0, "why": "w", "neutral": None, "attributed_to": None}
    assert [(m["text"], m["source"]) for m in body["sentences"][1]["marks"]] == [("secretly want", "ai")]
    assert [(m["text"], m["source"]) for m in body["sentences"][0]["marks"]] == [("reckless", "model")]
    assert body["rating"] == {"score": 5, "flagged": 2, "own": 2}
    assert body["sentences"][0]["bias"] == []
    assert body["ai_only"] == [1]


def test_loaded_words_inside_quotes_are_marked_and_never_rewritten(client, monkeypatch):
    from factsfirst.rewrite import Rewrite

    text = 'The council approved the plan. "This reckless plan will hurt families," the mayor said.'
    monkeypatch.setattr(server, "rewrite", lambda *a: Rewrite("H", [], {1: {"reckless": "risky"}}))
    s = client.post("/analyze", json={"title": "T", "text": text, "engine": "local"}).json()["sentences"][1]
    assert s["quoted"] > 0.6
    assert s["loaded"][0]["quoted"] is True
    assert s["loaded"][0]["neutral"] is None


def test_sourcing_note_passes_through(client, monkeypatch):
    from factsfirst.rewrite import Rewrite

    note = {"one_sided": True, "summary": "Quotes three critics of the bill and no supporters."}
    monkeypatch.setattr(server, "rewrite", lambda *a: Rewrite("H", [], {}, {}, note))
    body = client.post("/analyze", json={"title": "T", "text": "The bill passed. It was close.", "engine": "local"}).json()
    assert body["sourcing"] == note


def test_name_swap_result_is_attached_to_its_sentence(client, monkeypatch):
    from factsfirst.rewrite import Rewrite

    rw = Rewrite("H", [], {}, {}, None, {1: {"names": [{"text": "Smith", "kind": "person"}], "flipped": None}})
    monkeypatch.setattr(server, "rewrite", lambda *a: rw)
    # The stub engine scores "reckless" 0.9; hiding the name changes nothing, so no swap line is reported.
    body = client.post("/analyze", json={"title": "T", "text": "One fact here. Smith made a reckless claim.", "engine": "local"}).json()
    assert body["sentences"][1]["swap"] is None and body["sentences"][0]["swap"] is None


def test_article_route_returns_the_article_analyzed_and_grouped_in_its_paragraphs(client, monkeypatch):
    from factsfirst import coverage

    monkeypatch.setattr(coverage, "fetch_article", lambda url: {"title": "T", "text": "T\n- Published\nOne fact stated plainly. A reckless claim.\nSecond paragraph is here.", "url": url, "image": "i.jpg"})
    body = client.post("/article", json={"url": "https://www.foxnews.com/a"}).json()
    assert body["article"] == {"title": "T", "url": "https://www.foxnews.com/a", "image": "i.jpg", "outlet": "Fox News", "lean": "right"}
    assert body["paragraphs"] == [[1, 2], [3]]
    assert body["analysis"]["sentences"][2]["loaded"][0]["word"] == "reckless"
    monkeypatch.setattr(coverage, "fetch_article", lambda url: None)
    assert "could not read" in client.post("/article", json={"url": "https://www.foxnews.com/unread"}).json()["message"].lower()  # /a is kept from the first read
