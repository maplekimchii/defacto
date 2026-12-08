from factsfirst.rewrite import parse_rewrite, rewrite


def test_parse_rewrite_drops_bad_source_ids_and_fences():
    raw = ('```json\n{"headline": "Council passes budget", '
           '"claims": [{"text": "Vote was 7-4.", "source_ids": [0]}, {"text": "x", "source_ids": [99]}], '
           '"neutral": [{"sentence_id": 1, "word": "slashes", "replacement": "cuts"}]}\n```')
    r = parse_rewrite(raw, ["A.", "B."])
    assert r.headline == "Council passes budget"
    assert [c["text"] for c in r.claims] == ["Vote was 7-4."]
    assert r.neutral == {1: {"slashes": "cuts"}}


def test_rewrite_without_key_returns_none(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert rewrite("T", ["A."], [], {}) is None


def test_parse_rewrite_keeps_valid_bias_tags_only():
    raw = (
        '{"headline": "H", "claims": [], "neutral": [], "bias": ['
        '{"sentence_id": 0, "type": "mind_reading", "quote": "secretly want", "why": "claims a hidden motive", "neutral": null, "attributed_to": "the writer"},'
        '{"sentence_id": 0, "type": "made_up_type", "quote": "secretly"},'
        '{"sentence_id": 1, "type": "loaded_wording", "quote": "not in the sentence"},'
        '{"sentence_id": 7, "type": "loaded_wording", "quote": "x"}]}'
    )
    r = parse_rewrite(raw, sentences=["Democrats Secretly Want power.", "It passed."])
    assert r.bias == {0: [{"type": "mind_reading", "quote": "Secretly Want", "start": 10, "end": 23,
                           "why": "claims a hidden motive", "neutral": None, "attributed_to": "the writer"}]}


def test_detect_prompt_lists_types_only_when_asked():
    from factsfirst.rewrite import detect_system

    assert "Mind reading" in detect_system("types")
    assert "Mind reading" not in detect_system("plain")


def test_quoted_loaded_words_are_not_sent_for_rewording():
    from factsfirst.highlight import LoadedWord
    from factsfirst.rewrite import build_messages

    words = {0: [LoadedWord("reckless", 1, 9, 0.4, quoted=True), LoadedWord("slammed", 20, 27, 0.3)]}
    msg = build_messages("T", ["x"], [], words)[0]["content"]
    assert "[0] slammed" in msg and "reckless" not in msg


def test_parse_rewrite_reads_sourcing():
    raw = '{"headline": "H", "claims": [], "neutral": [], "bias": [], "sourcing": {"one_sided": false, "summary": "Quotes both parties."}}'
    assert parse_rewrite(raw, ["A."]).sourcing == {"one_sided": False, "summary": "Quotes both parties."}


def test_openrouter_key_routes_claude_through_the_gateway(monkeypatch):
    from factsfirst import rewrite

    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert not rewrite.has_key() and rewrite.gateway() == {}
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    assert rewrite.has_key()
    assert rewrite.gateway() == {"base_url": "https://openrouter.ai/api", "auth_token": "k"}
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    assert rewrite.gateway() == {}
