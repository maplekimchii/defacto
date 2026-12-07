import os
import subprocess
import sys


def test_skips_without_key():
    env = {k: v for k, v in os.environ.items() if k != "TYPESAFE_API_KEY"}
    r = subprocess.run([sys.executable, "-m", "factsfirst.baseline_jev"], env=env, capture_output=True, text=True)
    assert r.returncode == 0
    assert "TYPESAFE_API_KEY not set" in r.stderr


def test_metrics_shape():
    from factsfirst.baseline_jev import metrics

    m = metrics([0, 1, 1, 0], [0, 1, 0, 0], ["non-biased", "biased"])
    assert m["n"] == 4
    assert m["metrics"]["accuracy"] == 0.75
    assert m["confusion_matrix"] == [[2, 0], [1, 1]]
    assert set(m["classification_report"]) >= {"non-biased", "biased", "macro avg"}
