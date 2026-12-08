"""What gets marked on the page. One sentence's loaded words (local model) and bias spans
(Claude) become non-overlapping marks, each with at most one safe replacement. Also the
article's 1-5 rating, from the share of the writer's own sentences that carry a flag."""

from __future__ import annotations

from factsfirst.biases import BIAS_TYPES
from factsfirst.highlight import LoadedWord
from factsfirst.quotes import inside

FLAG = 0.5
MOSTLY_QUOTE = 0.6
NO_REWORD = {"identity_detail", "unsupported_claim"}  # rewording these would change the facts


def _neutral(text: str, start: int, neutral: str | None, types: list[dict]) -> str | None:
    if neutral is None or neutral.strip().lower() == text.lower() or NO_REWORD & {t["type"] for t in types}:
        return None
    neutral = neutral.strip()
    # ponytail: word-count guard against a rewording that just chops a phrase and leaves a broken
    # sentence ("has also proven to be effective" -> "has also"); a grammar check if this misfires.
    if neutral and len(text.split()) >= 4 and len(neutral.split()) * 2 < len(text.split()):
        return None
    if start == 0:  # sentence start: keep the capital; deleting the first word would need one too
        return neutral[:1].upper() + neutral[1:] if neutral else None
    return neutral


def build_marks(sentence: str, loaded: list[LoadedWord], bias: list[dict], quote_spans: list[tuple[int, int]], llm: bool = False) -> list[dict]:
    """`llm`: Claude reviewed the model's words, so a model-only word it left unchanged is noise and is dropped."""
    groups: list[dict] = []  # merged AI spans
    for b in sorted(bias, key=lambda b: b["start"]):
        t = {"type": b["type"], "label": BIAS_TYPES[b["type"]][0], "why": b.get("why") or ""}
        part = {"start": b["start"], "end": b["end"], "neutral": b.get("neutral")}
        if groups and b["start"] < groups[-1]["end"]:
            g = groups[-1]
            g["end"] = max(g["end"], b["end"])
            g["types"].append(t)
            g["parts"].append(part)
            g["attributed_to"] = g["attributed_to"] or b.get("attributed_to")
        else:
            groups.append({"start": b["start"], "end": b["end"], "types": [t], "parts": [part], "source": "ai", "attributed_to": b.get("attributed_to")})
    for g in groups:
        # A replacement is usable only if it was written for exactly the merged words.
        g["neutral"] = next((p["neutral"] for p in g.pop("parts") if (p["start"], p["end"]) == (g["start"], g["end"])), None)

    for w in loaded:
        hit = next((g for g in groups if w.start < g["end"] and g["start"] < w.end), None)
        if hit:
            hit["source"] = "both"
        else:
            groups.append({"start": w.start, "end": w.end, "types": [], "source": "model", "neutral": w.neutral, "attributed_to": None})

    marks = []
    for g in sorted(groups, key=lambda g: g["start"]):
        text = sentence[g["start"] : g["end"]]
        touches_quote = any(g["start"] < b and a < g["end"] for a, b in quote_spans)
        neutral = None if touches_quote or g["attributed_to"] else _neutral(text, g["start"], g["neutral"], g["types"])
        if llm and g["source"] == "model" and neutral is None and not touches_quote:
            continue
        marks.append({
            "start": g["start"],
            "end": g["end"],
            "text": text,
            "source": g["source"],
            "types": g["types"],
            # Never reworded: a quote, or a description of an event we cannot check (observed or claimed).
            "neutral": neutral,
            "quoted": inside(quote_spans, g["start"], g["end"]),
            "attributed_to": g["attributed_to"],
        })
    return marks


CUTS = (0.1, 0.2, 0.35)  # share of the writer's own sentences flagged: below each -> 2, 3, 4; above -> 5


def rating(sentences: list[dict]) -> dict:
    own = [s for s in sentences if s["quoted"] < MOSTLY_QUOTE]
    flagged = sum(1 for s in own if s["biased_prob"] >= FLAG or any(not m["quoted"] for m in s["marks"]))
    share = flagged / len(own) if own else 0.0
    score = 1 if flagged == 0 else 2 + sum(share >= c for c in CUTS)
    return {"score": score, "flagged": flagged, "own": len(own)}
