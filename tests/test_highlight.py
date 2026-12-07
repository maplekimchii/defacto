from factsfirst.highlight import merge_tokens


def test_merge_tokens_joins_subwords_with_offsets():
    text = "Senator slammed the reckless bill."
    tokens = ["", "Senator", " sla", "mmed", " the", " reckless", " bill", ".", ""]
    values = [0, 0.1, 0.3, 0.2, 0.0, 0.6, 0.05, 0.0, 0]
    words = {w.word: w for w in merge_tokens(text, tokens, values)}
    assert abs(words["slammed"].score - 0.5) < 1e-9
    assert text[words["reckless"].start : words["reckless"].end] == "reckless"


def test_merge_tokens_skips_punctuation():
    words = merge_tokens("Bad.", ["Bad", "."], [0.4, 0.9])
    assert [w.word for w in words] == ["Bad"]


def test_merge_tokens_handles_trailing_space_tokens_and_apostrophes():
    # SHAP's text masker on sentencepiece models yields tokens with trailing spaces.
    text = "It's a disastrous plan"
    tokens = ["It's ", "a ", "disas", "trous ", "plan"]
    words = {w.word: w for w in merge_tokens(text, tokens, [0.1, 0, 0.2, 0.3, 0])}
    assert abs(words["disastrous"].score - 0.5) < 1e-9
    assert "It's" in words


def test_function_words_are_never_loaded():
    from factsfirst.highlight import content_words

    words = merge_tokens("Critics say the radical left", ["Critics ", "say ", "the ", "radical ", "left"], [0, 0, 0.5, 0.3, 0.1])
    assert [w.word for w in content_words(words)] == ["Critics", "say", "radical", "left"]
