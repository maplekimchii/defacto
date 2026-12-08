"""Score an engine on newsChecker's BABE test split: binary bias (312), and for Jev also
opinion (263, 'unknown' dropped). `--criteria` is the A/B: the one-line definition of bias
("plain") against the list of bias types in biases.py ("types").

    python -m factsfirst.baseline --engine jev --criteria types      # needs TYPESAFE_API_KEY
    python -m factsfirst.baseline --engine claude --criteria plain   # needs OPENROUTER_API_KEY or ANTHROPIC_API_KEY

Skips (exit 0) without the key. Raw replies are cached in results/raw/ so reruns are free.
The summary matches newsChecker's baseline_llm JSON (model, n, metrics, classification_report,
confusion_matrix).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from factsfirst.engines import NEWSCHECKER_DIR, OPINIONS
from factsfirst.jev import BATCH, MODEL as JEV_MODEL, JevEngine, parse_response
from factsfirst.rewrite import MODEL as CLAUDE_MODEL, detect, has_key

RESULTS = Path(__file__).resolve().parent.parent / "results"


def metrics(y_true: list[int], y_pred: list[int], names: list[str]) -> dict:
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

    labels = list(range(len(names)))
    return {
        "n": len(y_true),
        "metrics": {
            "accuracy": float(accuracy_score(y_true, y_pred)),
            "macro_f1": float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        },
        "classification_report": classification_report(
            y_true, y_pred, labels=labels, target_names=names, zero_division=0, output_dict=True
        ),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }


def cached(tag: str, batch: list[str], fetch) -> dict:
    """Raw reply for one batch, from results/raw/ when this exact request was made before."""
    (RESULTS / "raw").mkdir(parents=True, exist_ok=True)
    f = RESULTS / "raw" / f"{tag}_{hashlib.sha1(json.dumps([tag, batch]).encode()).hexdigest()[:16]}.json"
    if not f.exists():
        f.write_text(json.dumps(fetch(batch)))
    return json.loads(f.read_text())


def batches(sentences: list[str]):
    for i in range(0, len(sentences), BATCH):
        print(f"[baseline] {min(i + BATCH, len(sentences))}/{len(sentences)}", file=sys.stderr)
        yield sentences[i : i + BATCH]


def run_jev(sentences: list[str], criteria: str):
    engine = JevEngine(os.environ["TYPESAFE_API_KEY"], criteria=criteria)
    labels = [lab for b in batches(sentences) for lab in parse_response(cached(f"jev-{JEV_MODEL}-{criteria}", b, engine.raw), len(b))]
    return [int(l.biased_prob >= 0.5) for l in labels], [l.opinion for l in labels]


def run_claude(sentences: list[str], criteria: str):
    preds = []
    for b in batches(sentences):
        tags = cached(f"claude-{CLAUDE_MODEL}-{criteria}", b, lambda x: {str(k): v for k, v in detect(x, criteria).items()})
        preds += [int(str(i) in tags) for i in range(len(b))]
    return preds, None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["jev", "claude"], default="jev")
    ap.add_argument("--criteria", choices=["plain", "types"], default="types")
    args = ap.parse_args(argv)

    if args.engine == "jev" and not os.environ.get("TYPESAFE_API_KEY"):
        print("[baseline] TYPESAFE_API_KEY not set — skipping.", file=sys.stderr)
        return 0
    if args.engine == "claude" and not has_key():
        print("[baseline] OPENROUTER_API_KEY / ANTHROPIC_API_KEY not set — skipping.", file=sys.stderr)
        return 0

    sys.path.insert(0, str(NEWSCHECKER_DIR))
    from src.data import load_splits

    test = load_splits(NEWSCHECKER_DIR / "data" / "processed").test.reset_index(drop=True)
    run = run_jev if args.engine == "jev" else run_claude
    biased, opinions = run(test["text"].tolist(), args.criteria)

    binary = metrics(test["label"].astype(int).tolist(), biased, ["non-biased", "biased"])
    binary["metrics"]["biased_f1"] = binary["classification_report"]["biased"]["f1-score"]
    model = JEV_MODEL if args.engine == "jev" else CLAUDE_MODEL
    result = {"model": model, "criteria": args.criteria, **binary, "timestamp": int(time.time())}
    if opinions:
        keep = [i for i, o in enumerate(test["opinion_label"]) if o in OPINIONS]
        result["opinion"] = metrics(
            [OPINIONS.index(test["opinion_label"][i]) for i in keep], [OPINIONS.index(opinions[i]) for i in keep], list(OPINIONS)
        )
    out = RESULTS / f"baseline_{args.engine}_{args.criteria}_{result['timestamp']}.json"
    out.write_text(json.dumps(result, indent=2))
    print(json.dumps({"binary": binary["metrics"], "opinion": result.get("opinion", {}).get("metrics")}, indent=2))
    print(f"[baseline] wrote {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
