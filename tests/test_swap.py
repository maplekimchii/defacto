from factsfirst.engines import Labels
from factsfirst.rewrite import parse_rewrite
from factsfirst.swap import anonymise, swap_tests

S = "Trump blatantly accused Zelensky of tampering with Ukraine, Trump said."
NAMES = [{"text": "Trump", "kind": "person"}, {"text": "Zelensky", "kind": "person"}, {"text": "Ukraine", "kind": "country"}]


def test_anonymise_numbers_names_by_kind_and_reuses_the_number():
    assert anonymise(S, NAMES) == "Person1 blatantly accused Person2 of tampering with Country1, Person1 said."


def test_swap_tests_report_a_change_of_a_fifth_or_more_only():
    sentences = [S, "Women should stay in the kitchen."]
    scores = {S: 0.91, anonymise(S, NAMES): 0.38, sentences[1]: 0.8, "Men should stay in the kitchen.": 0.7}
    items = {0: {"names": NAMES, "flipped": None}, 1: {"names": [], "flipped": "Men should stay in the kitchen."}}
    out = swap_tests(sentences, items, lambda texts: [Labels(scores[t], "factual") for t in texts])
    assert out == {0: {"names": {"text": anonymise(S, NAMES), "from": 0.91, "to": 0.38}}}


def test_parse_rewrite_keeps_swap_names_that_are_in_the_sentence():
    raw = ('{"headline": "H", "claims": [], "neutral": [], "bias": [], "swap": ['
           '{"sentence_id": 0, "names": [{"text": "Trump", "kind": "person"}, {"text": "Biden", "kind": "person"}], "flipped": null},'
           '{"sentence_id": 5, "names": [], "flipped": "x"}]}')
    assert parse_rewrite(raw, [S]).swap == {0: {"names": [{"text": "Trump", "kind": "person"}], "flipped": None}}
