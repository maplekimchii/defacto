"""Which way an article leans, read on this machine with no Claude call: a second opinion beside lean.estimate.

The reading comes from a published left/centre/right classifier (matous-volf/political-leaning-politics,
CC BY-NC 4.0, built on launch/POLITICS) with two changes of ours:
- it scores each paragraph, outlet names hidden, and the paragraphs are averaged. The classifier was trained
  mostly on short statements and reads at most 512 tokens, so one pass over an article sees only its top.
- a small calibration layer (direction.json) corrects its habit of calling most news "left". It is fitted on
  defacto's saved articles against each outlet's AllSides rating: `python -m factsfirst.direction`.
"""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path

from factsfirst import lean

MODEL = "matous-volf/political-leaning-politics"
TOKENIZER = "launch/POLITICS"  # the model's repository ships no tokenizer; this is its base model's
WEIGHTS = Path(__file__).with_name("direction.json")
LABELS = ("left", "centre", "right")
MIN_WORDS = 12  # shorter lines are bylines, captions and headings
MAX_PARAGRAPHS = 60
_lock = threading.Lock()
_loaded: tuple | None = None


def paragraphs(text: str) -> list[str]:
    return [p for p in lean.hide_outlets(text).splitlines() if len(p.split()) >= MIN_WORDS][:MAX_PARAGRAPHS]


def classify(chunks: list[str]) -> list[list[float]]:
    """[left, centre, right] probabilities for each chunk, from the published model as it is."""
    global _loaded
    import torch

    with _lock:  # one model, one thread at a time
        if _loaded is None:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            from factsfirst.engines import pick_device

            device = pick_device()
            _loaded = (AutoTokenizer.from_pretrained(TOKENIZER), AutoModelForSequenceClassification.from_pretrained(MODEL).to(device).eval(), device)
        tok, model, device = _loaded
        out: list[list[float]] = []
        with torch.no_grad():
            for i in range(0, len(chunks), 16):
                enc = tok(chunks[i:i + 16], truncation=True, padding=True, max_length=512, return_tensors="pt").to(device)
                out += torch.softmax(model(**enc).logits, -1).cpu().tolist()
        return out


def raw(text: str, classify=classify) -> list[float] | None:
    """Mean [left, centre, right] over the article's paragraphs; None when it has none long enough."""
    chunks = paragraphs(text)
    if not chunks:
        return None
    return [sum(c) / len(chunks) for c in zip(*classify(chunks))]


def calibrate(p: list[float], weights: dict) -> list[float]:
    """The calibration layer: a three-class logistic regression on the log of the raw probabilities."""
    x = [math.log(min(max(v, 1e-4), 1)) for v in p]
    z = [sum(w * v for w, v in zip(row, x)) + b for row, b in zip(weights["coef"], weights["intercept"])]
    top = max(z)
    e = [math.exp(v - top) for v in z]
    return [v / sum(e) for v in e]


def read(text: str, classify=classify, weights: dict | None = None) -> dict:
    """{local, local_label}: `local` on lean.estimate's scale, -2 (left) to 2 (right). Both None for a text with
    no paragraph to read.
    ponytail: no check that the text is political at all, so a sports report gets a reading too; the app shows
    it only beside Claude's estimate. Add a politicalness filter if this ever stands alone."""
    p = raw(text, classify)
    if p is None:
        return {"local": None, "local_label": None}
    p = calibrate(p, weights or json.loads(WEIGHTS.read_text()))
    return {"local": round(2 * (p[2] - p[0]), 2), "local_label": LABELS[max(range(3), key=p.__getitem__)]}


if __name__ == "__main__":
    # Fit the calibration layer on the saved articles, report how it does on outlets it has not seen,
    # then write direction.json and the `local` reading of every saved article.
    import statistics
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    from sklearn.linear_model import LogisticRegression

    from factsfirst import coverage, feeds, history

    saved = feeds.leans()
    read_before = history.entries()
    rating = {o["name"]: o["lean"] for o in coverage.OUTLETS}
    urls = list(dict.fromkeys([*saved, *(e["url"] for e in read_before)]))

    def fetch(url: str) -> str | None:
        try:
            art = coverage.fetch_article(url)
            return art and art["text"]
        except Exception:
            return None

    with ThreadPoolExecutor(12) as pool:
        texts = dict(zip(urls, pool.map(fetch, urls)))
    raws = {u: r for u, t in texts.items() if t and (r := raw(t))}
    train = [u for u in saved if u in raws and rating.get(saved[u]["outlet"])]
    X = np.log(np.clip([raws[u] for u in train], 1e-4, 1))
    y = np.array([LABELS.index(rating[saved[u]["outlet"]]) for u in train])
    groups = np.array([saved[u]["outlet"] for u in train])
    fit = lambda X, y: LogisticRegression(C=0.3, max_iter=2000, class_weight="balanced").fit(X, y)  # noqa: E731
    held = np.zeros((len(train), 3))
    for g in set(groups):  # each outlet is scored by a layer that never saw it
        held[groups == g] = fit(X[groups != g], y[groups != g]).predict_proba(X[groups == g])
    means = {g: statistics.mean(2 * (held[groups == g][:, 2] - held[groups == g][:, 0])) for g in set(groups) if (groups == g).sum() >= 3}
    check = feeds.agreement([{"outlet": g, "tilt": m, "scored": 3} for g, m in means.items()], rating)
    print(f"{len(train)} articles, {len(set(groups))} outlets. Held-out outlets: {(held.argmax(1) == y).mean():.0%} of articles on their outlet's side; "
          f"{check['agree']} of {check['n']} outlets on their rated side, {check['opposite']} opposite; "
          f"outlet means against rating r={statistics.correlation(list(means.values()), [LABELS.index(rating[g]) for g in means]):.2f}")
    model = fit(X, y)
    weights = {"coef": model.coef_.round(4).tolist(), "intercept": model.intercept_.round(4).tolist(),
               "fitted_on": f"{len(train)} articles from {len(set(groups))} outlets", "held_out": check}
    WEIGHTS.write_text(json.dumps(weights, indent=1) + "\n")
    blank = {"local": None, "local_label": None}
    for u, e in saved.items():
        e.update(read(texts[u], weights=weights) if texts.get(u) else blank)
    feeds._save("leans.json", saved)
    for e in read_before:
        e.update(read(texts[e["url"]], weights=weights) if texts.get(e["url"]) else blank)
    (history.data_dir() / "history.json").write_text(json.dumps(read_before, indent=1))
    print("wrote", WEIGHTS.name, "and the local reading of", sum(e.get("local") is not None for e in saved.values()), "saved articles")
