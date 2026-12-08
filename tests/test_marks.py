from factsfirst.highlight import LoadedWord
from factsfirst.marks import build_marks, rating

S = "The far-left firebrand slammed the plan."


def ai(quote, type="loaded_wording", sentence=S, **kw):
    at = sentence.find(quote)
    return {"type": type, "quote": quote, "start": at, "end": at + len(quote), "why": "w", "neutral": None, "attributed_to": None, **kw}


def test_model_word_inside_ai_span_is_one_mark():
    marks = build_marks(S, [LoadedWord("firebrand", 13, 22, 0.4)], [ai("far-left firebrand", "name_calling", neutral="progressive lawmaker")], [])
    assert len(marks) == 1
    m = marks[0]
    assert (m["start"], m["end"], m["text"], m["source"]) == (4, 22, "far-left firebrand", "both")
    assert m["types"] == [{"type": "name_calling", "label": "Name-calling", "why": "w"}]
    assert m["neutral"] == "progressive lawmaker"


def test_model_word_alone_keeps_its_own_neutral():
    marks = build_marks(S, [LoadedWord("slammed", 23, 30, 0.4, neutral="criticized")], [], [])
    assert marks == [
        {"start": 23, "end": 30, "text": "slammed", "source": "model", "types": [], "neutral": "criticized", "quoted": False, "attributed_to": None}
    ]


def test_overlapping_ai_spans_merge_and_keep_both_types():
    marks = build_marks(S, [], [ai("far-left firebrand", "name_calling", neutral="lawmaker"), ai("firebrand slammed", "loaded_wording", neutral="lawmaker criticized")], [])
    assert len(marks) == 1
    assert (marks[0]["start"], marks[0]["end"]) == (4, 30)
    assert [t["type"] for t in marks[0]["types"]] == ["name_calling", "loaded_wording"]
    assert marks[0]["neutral"] is None  # neither replacement covers the merged words


def test_marks_are_sorted_and_do_not_overlap():
    marks = build_marks(S, [LoadedWord("slammed", 23, 30, 0.4)], [ai("far-left firebrand", "name_calling")], [])
    assert [m["text"] for m in marks] == ["far-left firebrand", "slammed"]


def test_mark_in_a_quote_is_never_reworded():
    s = '"This reckless plan fails," she said.'
    marks = build_marks(s, [], [ai("reckless", sentence=s, neutral="risky")], [(0, 26)])
    assert marks[0]["quoted"] is True and marks[0]["neutral"] is None


def test_mark_crossing_a_quote_edge_is_not_reworded():
    s = 'He blasted the "reckless plan" again.'
    marks = build_marks(s, [], [ai('blasted the "reckless', sentence=s, neutral="criticized the")], [(15, 30)])
    assert marks[0]["quoted"] is False and marks[0]["neutral"] is None


def test_noop_and_fact_changing_replacements_are_dropped():
    assert build_marks(S, [], [ai("slammed", neutral="Slammed")], [])[0]["neutral"] is None
    assert build_marks(S, [], [ai("far-left", "identity_detail", neutral="")], [])[0]["neutral"] is None
    assert build_marks(S, [], [ai("slammed the plan", "unsupported_claim", neutral="x")], [])[0]["neutral"] is None


def test_replacement_at_sentence_start_keeps_the_capital():
    s = "Radical lawmakers passed it."
    assert build_marks(s, [], [ai("Radical lawmakers", sentence=s, neutral="lawmakers")], [])[0]["neutral"] == "Lawmakers"
    assert build_marks(s, [], [ai("Radical", sentence=s, neutral="")], [])[0]["neutral"] is None
    assert build_marks(S, [], [ai("far-left", neutral="")], [])[0]["neutral"] == ""  # delete a modifier mid-sentence


def sent(prob=0.1, quoted=0.0, marks=()):
    return {"biased_prob": prob, "quoted": quoted, "marks": list(marks)}


def test_rating_cut_points():
    assert rating([sent()] * 10) == {"score": 1, "flagged": 0, "own": 10}
    assert rating([sent(0.9)] + [sent()] * 19)["score"] == 2
    assert rating([sent(0.9)] + [sent()] * 9)["score"] == 3
    assert rating([sent(0.9)] * 3 + [sent()] * 7)["score"] == 4
    assert rating([sent(0.9)] * 4 + [sent()] * 6)["score"] == 5


def test_rating_ignores_quotes_and_counts_ai_marks():
    quoted = sent(0.95, quoted=0.8)
    ai_only = sent(0.2, marks=[{"quoted": False}])
    quoted_mark = sent(0.2, marks=[{"quoted": True}])
    assert rating([quoted, ai_only, quoted_mark, sent()]) == {"score": 4, "flagged": 1, "own": 3}
    assert rating([]) == {"score": 1, "flagged": 0, "own": 0}


def test_a_charged_description_of_an_event_is_labelled_not_reworded():
    s = "Officers aggressively shoved protesters."
    m = build_marks(s, [], [ai("aggressively shoved", sentence=s, neutral="pushed", attributed_to="the writer")], [])[0]
    assert m["neutral"] is None and m["attributed_to"] == "the writer"


def test_model_word_claude_judged_neutral_is_not_marked():
    words = [LoadedWord("plan", 35, 39, 0.3, neutral="plan"), LoadedWord("slammed", 23, 30, 0.4, neutral="criticized")]
    assert [m["text"] for m in build_marks(S, words, [], [], llm=True)] == ["slammed"]
    assert len(build_marks(S, words, [], [])) == 2  # without Claude the model's words all stay
    quoted = [LoadedWord("slammed", 23, 30, 0.4, quoted=True)]
    assert len(build_marks(S, quoted, [], [(20, 40)], llm=True)) == 1  # quoted words were never sent to Claude


def test_a_replacement_that_cuts_a_phrase_short_is_dropped():
    s = "She has also proven to be an effective politician."
    cut = ai("has also proven to be an effective politician", "opinion_as_fact", sentence=s, neutral="has also")
    assert build_marks(s, [], [cut], [])[0]["neutral"] is None
    kept = ai("has also proven to be an effective politician", "opinion_as_fact", sentence=s, neutral="has also won several elections")
    assert build_marks(s, [], [kept], [])[0]["neutral"] == "has also won several elections"
