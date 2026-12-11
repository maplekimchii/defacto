"""Check the lean estimate against Baly et al. 2020 (AllSides article labels), on their
media split: test articles come from outlets a trained model never saw. Their BERT scores
36.8% there, their best model 51.4%.

    uv run --env-file .env python -m factsfirst.leancheck --n 300

Articles and Claude's replies are cached in results/raw/, so a rerun costs nothing.
"""

from __future__ import annotations

import argparse
import json
import random
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from factsfirst import lean

REPO = "https://raw.githubusercontent.com/ramybaly/Article-Bias-Prediction/main/data/"
RAW = Path("results/raw")
LABELS = ("left", "centre", "right")  # Baly's 0, 1, 2


def score(pairs: list[tuple[str, str | None]]) -> dict:
    """pairs of (truth, predicted); a prediction of None (no signal) counts as centre."""
    got = [(t, p or "centre") for t, p in pairs]
    recall = {c: round(sum(p == c for t, p in got if t == c) / max(1, sum(t == c for t, _ in got)), 3) for c in LABELS}
    return {
        "n": len(got),
        "accuracy": round(sum(t == p for t, p in got) / len(got), 3),
        "macro_recall": round(sum(recall.values()) / 3, 3),
        "recall": recall,
        "no_signal": sum(p is None for _, p in pairs),
        "confusion": {t: {p: sum(1 for a, b in got if (a, b) == (t, p)) for p in LABELS} for t in LABELS},
    }


def _cached(path: Path, make) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    out = make()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out))
    return out


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read().decode()


def run_one(row: tuple[str, int]) -> tuple[str, str | None] | None:
    aid, bias = row
    try:
        art = _cached(RAW / "baly" / f"{aid}.json", lambda: json.loads(_get(f"{REPO}jsons/{aid}.json")))
        est = _cached(RAW / "lean" / f"{aid}.json", lambda: lean.estimate(art["title"], art["content"]) or {})
    except Exception as e:  # one bad article or call must not end the run
        print(aid, "failed:", e)
        return None
    return LABELS[bias], est.get("label")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    args = ap.parse_args()
    rows = [line.split("\t") for line in _get(REPO + "splits/media/test.tsv").splitlines()[1:]]
    sample = random.Random(42).sample([(a, int(b)) for a, b in rows], args.n)
    with ThreadPoolExecutor(8) as pool:
        pairs = [p for p in pool.map(run_one, sample) if p]
    out = {"dataset": "Baly et al. 2020, media split, test", "model": lean.rewrite.MODEL, "outlet_names_hidden": True, **score(pairs)}
    path = Path(f"results/lean_baly_{int(time.time())}.json")
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1), "\n->", path)


if __name__ == "__main__":
    main()
