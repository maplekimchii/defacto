from factsfirst.quotes import inside, quote_spans, quoted_share


def spans_text(t):
    return [t[a:b] for a, b in quote_spans(t)]


def test_curly_and_straight_quotes():
    t = 'Trump slammed Democrats, calling it “a witch hunt.” He added, "It is a disgrace."'
    assert spans_text(t) == ["“a witch hunt.”", '"It is a disgrace."']


def test_single_word_scare_quotes_are_not_quotes():
    assert quote_spans('The so-called "reform" passed.') == []


def test_quote_split_by_sentence_splitting():
    assert spans_text('“First we win the House.') == ["“First we win the House."]
    assert spans_text('Then the Senate,” he said.') == ["Then the Senate,”"]


def test_share_and_inside():
    t = '"This is a total disaster for families," she said.'
    spans = quote_spans(t)
    assert quoted_share(t, spans) > 0.7
    assert inside(spans, t.index("disaster"), t.index("disaster") + 8)
    assert not inside(spans, t.index("said"), t.index("said") + 4)
