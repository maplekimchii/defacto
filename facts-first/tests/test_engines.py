from factsfirst.engines import to_labels


def test_to_labels_picks_argmax_opinion():
    out = to_labels([0.9, 0.1], [[0.1, 0.2, 0.7], [0.8, 0.1, 0.1]])
    assert out[0].biased_prob == 0.9 and out[0].opinion == "opinionated"
    assert out[1].opinion == "factual"
    assert out[1].opinion_probs == {"factual": 0.8, "somewhat": 0.1, "opinionated": 0.1}
