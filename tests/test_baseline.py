import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize("engine,var", [("jev", "TYPESAFE_API_KEY"), ("claude", "ANTHROPIC_API_KEY")])
def test_skips_without_key(engine, var):
    env = {k: v for k, v in os.environ.items() if k not in ("TYPESAFE_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENROUTER_API_KEY")}
    r = subprocess.run([sys.executable, "-m", "factsfirst.baseline", "--engine", engine], env=env, capture_output=True, text=True)
    assert r.returncode == 0
    assert f"{var} not set" in r.stderr


def test_metrics_shape():
    from factsfirst.baseline import metrics

    m = metrics([0, 1, 1, 0], [0, 1, 0, 0], ["non-biased", "biased"])
    assert m["n"] == 4
    assert m["metrics"]["accuracy"] == 0.75
    assert m["confusion_matrix"] == [[2, 0], [1, 1]]
    assert set(m["classification_report"]) >= {"non-biased", "biased", "macro avg"}
