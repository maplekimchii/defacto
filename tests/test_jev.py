import pytest

from factsfirst.jev import JevEngine, JevError, build_request, parse_response


def test_build_request_two_questions_per_sentence():
    body = build_request(["A.", "B."])
    assert set(body["questions"]) == {"b0", "o0", "b1", "o1"}
    assert set(body["questions"]["o1"]["criteria"]) == {"factual", "somewhat", "opinionated"}
    assert "B." in body["questions"]["b1"]["instructions"]
    assert body["state"] == "A. B."


def test_parse_response_maps_probabilities():
    resp = {"answers": {
        "b0": {"choice": "biased", "confidence": 0.8, "probabilities": {"biased": 0.8, "non-biased": 0.2}},
        "o0": {"choice": "somewhat", "confidence": 0.6,
               "probabilities": {"factual": 0.3, "somewhat": 0.6, "opinionated": 0.1}}}}
    [lab] = parse_response(resp, 1)
    assert lab.biased_prob == 0.8 and lab.opinion == "somewhat"


def test_parse_response_without_probabilities_uses_confidence():
    resp = {"answers": {"b0": {"choice": "non-biased", "confidence": 0.9},
                        "o0": {"choice": "factual", "confidence": 0.7}}}
    [lab] = parse_response(resp, 1)
    assert abs(lab.biased_prob - 0.1) < 1e-9 and lab.opinion == "factual"


def test_parse_response_rejects_empty_answers():
    with pytest.raises(JevError):
        parse_response({"answers": {}}, 1)


def test_engine_without_key_raises():
    with pytest.raises(JevError):
        JevEngine(None)


def test_missing_confidence_counts_as_sure():
    resp = {"answers": {"b0": {"choice": "non-biased", "confidence": None}, "o0": {"choice": "factual", "confidence": None}}}
    lab = parse_response(resp, 1)[0]
    assert lab.biased_prob == 0.0
    assert lab.opinion_probs["factual"] == 1.0


def test_classify_batches_requests(monkeypatch):
    seen = []

    def fake_raw(self, batch):
        seen.append(len(batch))
        return {"answers": {**{f"b{i}": {"choice": "biased", "confidence": 1} for i in range(len(batch))},
                            **{f"o{i}": {"choice": "factual", "confidence": 1} for i in range(len(batch))}}}

    monkeypatch.setattr(JevEngine, "raw", fake_raw)
    out = JevEngine("k").classify([f"s{i}" for i in range(45)])
    assert len(out) == 45
    assert sorted(seen) == [5, 20, 20]


def test_types_criteria_describe_each_bias_type():
    from factsfirst.biases import BIAS_TYPES

    biased = build_request(["A."], criteria="types")["questions"]["b0"]["criteria"]["biased"]
    assert all(label in biased for label, _ in BIAS_TYPES.values())
    plain = build_request(["A."], criteria="plain")["questions"]["b0"]["criteria"]["biased"]
    assert "Mind reading" not in plain
