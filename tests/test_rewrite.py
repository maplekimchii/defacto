from factsfirst.rewrite import parse_rewrite, rewrite


def test_parse_rewrite_drops_bad_source_ids_and_fences():
    raw = ('```json\n{"headline": "Council passes budget", '
           '"claims": [{"text": "Vote was 7-4.", "source_ids": [0]}, {"text": "x", "source_ids": [99]}], '
           '"neutral": [{"sentence_id": 1, "word": "slashes", "replacement": "cuts"}]}\n```')
    r = parse_rewrite(raw, n_sentences=2)
    assert r.headline == "Council passes budget"
    assert [c["text"] for c in r.claims] == ["Vote was 7-4."]
    assert r.neutral == {1: {"slashes": "cuts"}}


def test_rewrite_without_key_returns_none(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert rewrite("T", ["A."], [], {}) is None
