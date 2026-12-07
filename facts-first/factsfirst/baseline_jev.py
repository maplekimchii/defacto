"""Jev on newsChecker's BABE test split: binary bias (312) and opinion (263, 'unknown' dropped).

    python -m factsfirst.baseline_jev        # needs TYPESAFE_API_KEY; skips (exit 0) without it

Raw replies are cached in results/raw/ so reruns are free. The summary matches
newsChecker's baseline_llm JSON (model, n, metrics, classification_report, confusion_matrix).
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

from factsfirst.engines import NEWSCHECKER_DIR, OPINIONS
from factsfirst.jev import MODEL, JevEngine, parse_response

RESULTS = Path(__file__).resolve().parent.parent / "results"
BATCH = 20  # sentences per request (40 questions)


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


def classify_cached(engine: JevEngine, sentences: list[str]):
    (RESULTS / "raw").mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(0, len(sentences), BATCH):
        batch = sentences[i : i + BATCH]
        key = hashlib.sha1(json.dumps([MODEL, batch]).encode()).hexdigest()[:16]
        f = RESULTS / "raw" / f"jev_{key}.json"
        if not f.exists():
            f.write_text(json.dumps(engine.raw(batch)))
        out += parse_response(json.loads(f.read_text()), len(batch))
        print(f"[jev] {min(i + BATCH, len(sentences))}/{len(sentences)}", file=sys.stderr)
    return out


def main() -> int:
    if not os.environ.get("TYPESAFE_API_KEY"):
        print("[jev] TYPESAFE_API_KEY not set — skipping Jev baseline.", file=sys.stderr)
        return 0
    sys.path.insert(0, str(NEWSCHECKER_DIR))
    from src.data import load_splits

    test = load_splits(NEWSCHECKER_DIR / "data" / "processed").test.reset_index(drop=True)
    labels = classify_cached(JevEngine.from_env(), test["text"].tolist())

    binary = metrics(test["label"].astype(int).tolist(), [int(l.biased_prob >= 0.5) for l in labels], ["non-biased", "biased"])
    binary["metrics"]["biased_f1"] = binary["classification_report"]["biased"]["f1-score"]
    keep = [i for i, o in enumerate(test["opinion_label"]) if o in OPINIONS]
    opinion = metrics(
        [OPINIONS.index(test["opinion_label"][i]) for i in keep], [OPINIONS.index(labels[i].opinion) for i in keep], list(OPINIONS)
    )
    result = {"model": MODEL, **binary, "opinion": opinion, "timestamp": int(time.time())}
    out = RESULTS / f"baseline_jev_{result['timestamp']}.json"
    out.write_text(json.dumps(result, indent=2))
    print(json.dumps({"binary": binary["metrics"], "opinion": opinion["metrics"]}, indent=2))
    print(f"[jev] wrote {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
