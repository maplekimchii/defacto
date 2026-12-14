import json

from factsfirst import lean

TEXT = "Fox News reported that the senator wants lower taxes. The tax cut would free job creators, CNN said."


def reply(**over):
    return json.dumps({
        "economic": 1.5, "social": None, "summary": "Frames tax cuts as relief.",
        "evidence": [
            {"axis": "economic", "quote": "free job creators", "why": "pro-business framing"},
            {"axis": "social", "quote": "words that are not in the text", "why": "x"},
        ],
        **over,
    })


def test_hide_outlets_removes_outlet_names_from_what_claude_sees():
    hidden = lean.hide_outlets(TEXT)
    assert "Fox News" not in hidden and "CNN" not in hidden
    assert hidden.startswith("[outlet] reported")


def test_estimate_sends_no_outlet_name_and_keeps_only_evidence_found_in_the_text():
    sent = {}

    def call(system, messages, schema):
        sent["user"] = messages[0]["content"]
        return reply()

    out = lean.estimate("Senator wants tax cut | Fox News", TEXT, call=call)
    assert "Fox News" not in sent["user"] and "CNN" not in sent["user"]
    assert out["economic"] == 1.5 and out["social"] is None
    assert out["label"] == "right"
    assert out["evidence"] == [{"axis": "economic", "quote": "free job creators", "why": "pro-business framing"}]


def test_label_is_the_mean_of_the_axes_that_have_signal():
    assert lean.label(-1.5, None) == "left"
    assert lean.label(-2, 2) == "centre"
    assert lean.label(0.4, 0.2) == "centre"
    assert lean.label(None, 1) == "right"
    assert lean.label(None, None) is None


def test_estimate_clamps_scores_and_reports_no_signal():
    out = lean.estimate("T", TEXT, call=lambda *a: reply(economic=9, social=-7))
    assert (out["economic"], out["social"]) == (2, -2)
    out = lean.estimate("T", TEXT, call=lambda *a: reply(economic=None, social=None, evidence=[]))
    assert out["label"] is None


def test_estimate_is_none_when_claude_declines():
    assert lean.estimate("T", TEXT, call=lambda *a: None) is None


# ---- route and reading history ----
import pytest
from fastapi.testclient import TestClient

from factsfirst import history, server


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DEFACTO_DATA", str(tmp_path))
    server.app.state.local = object()
    server.app.state.highlighter = object()
    with TestClient(server.app) as c:
        yield c


EST = {"economic": 1.0, "social": None, "label": "right", "summary": "s", "evidence": []}


def test_lean_route_records_the_article_in_the_reading_history(client, monkeypatch):
    monkeypatch.setattr(lean, "estimate", lambda title, text: EST)
    body = client.post("/lean", json={"title": "T", "text": "x", "url": "https://www.cnn.com/a#top"}).json()
    assert body["label"] == "right"
    client.post("/lean", json={"title": "T again", "text": "x", "url": "https://www.cnn.com/a"})  # same article: one entry
    (entry,) = client.get("/history").json()["articles"]
    assert (entry["url"], entry["outlet"], entry["title"], entry["economic"]) == ("https://www.cnn.com/a", "CNN", "T again", 1.0)


def test_lean_route_without_a_url_records_nothing_and_failure_is_soft(client, monkeypatch):
    monkeypatch.setattr(lean, "estimate", lambda title, text: EST)
    client.post("/lean", json={"title": "T", "text": "pasted"})
    assert client.get("/history").json()["articles"] == []
    monkeypatch.setattr(lean, "estimate", lambda title, text: 1 / 0)
    assert client.post("/lean", json={"title": "T", "text": "x", "url": "https://www.cnn.com/a"}).json() == {
        "message": "Lean estimate is unavailable right now.", "loaded": None, "opinion": None, "local": None, "local_label": None}  # what this machine read still comes back


def test_history_can_be_deleted(client):
    history.record({"url": "https://www.cnn.com/a", "title": "T", **EST})
    client.delete("/history")
    assert history.entries() == []


def test_rating_and_lean_for_one_article_share_an_entry_whichever_arrives_first(client, monkeypatch):
    monkeypatch.setattr(lean, "estimate", lambda title, text: EST)
    client.post("/rating", json={"url": "https://www.cnn.com/a", "title": "T", "yours": 2, "defacto": 4})
    client.post("/lean", json={"title": "T", "text": "x", "url": "https://www.cnn.com/a"})
    client.post("/rating", json={"url": "https://www.cnn.com/b", "title": "B", "yours": 5, "defacto": 1})
    a, b = client.get("/history").json()["articles"]
    assert (a["yours"], a["defacto"], a["label"]) == (2, 4, "right")
    assert (b["yours"], b["defacto"], b["label"]) == (5, 1, None)


def test_rating_outside_one_to_five_is_refused(client):
    assert client.post("/rating", json={"url": "https://www.cnn.com/a", "yours": 9, "defacto": 3}).status_code == 422
