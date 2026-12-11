from factsfirst.leancheck import score


def test_score_counts_no_signal_as_centre_and_reports_per_class_recall():
    out = score([("left", "left"), ("left", "right"), ("centre", None), ("right", "right")])
    assert out["n"] == 4 and out["accuracy"] == 0.75 and out["no_signal"] == 1
    assert out["recall"] == {"left": 0.5, "centre": 1.0, "right": 1.0}
