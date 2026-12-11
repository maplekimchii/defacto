"""Where one article leans, read from its text alone.

Trained lean classifiers learn an outlet's house style (Baly et al. 2020: 80% on a random
split, 37% on outlets not seen in training), and an LLM told the outlet's name mostly
repeats the outlet's reputation. So Claude gets the article with outlet names removed and
must point at the words it judged by. Two axes, each -2..+2 or None for "no signal":
economic (left to right) and social (progressive to conservative). There is no ground
truth for the two-axis placement: it is an estimate and the UI says so.
"""

from __future__ import annotations

import re

from factsfirst import rewrite
from factsfirst.coverage import OUTLETS

MAX_CHARS = 9000
CUT = 0.5  # mean score beyond this is left or right; inside it, centre

_NAMES = sorted({o["name"] for o in OUTLETS} | {o["domain"] for o in OUTLETS}, key=len, reverse=True)
_OUTLET = re.compile(r"\b(?:the )?(?:" + "|".join(re.escape(n) for n in _NAMES) + r")\b", re.I)

SYSTEM = (
    "You estimate the political lean of one news article from its text alone. Outlet names are hidden on "
    "purpose: judge the writing, never guess the publisher.\n"
    "Score what the WRITER does: which side's framing, word choice and assumptions the article adopts, whose "
    "arguments it presents as fact, whose it presents as claims, and which facts it selects. Reporting what a "
    "politician said is not lean; neither is the topic itself.\n"
    "- economic: -2 (clearly left: favours public spending, regulation, redistribution, labour) to +2 (clearly "
    "right: favours markets, lower taxes, deregulation, business). 0 is balanced.\n"
    "- social: -2 (clearly progressive: on immigration, policing, gender, race, religion, civil liberties) to +2 "
    "(clearly conservative or traditional on the same). 0 is balanced.\n"
    "Use null for an axis the article gives no signal on (most articles touch one axis or neither; null is normal "
    "and better than a guess). Halves are allowed.\n"
    "- evidence: up to 6 short spans copied character for character from the article that most moved a score, "
    "each with its axis and why in at most 12 plain words. No evidence means the score should be 0 or null.\n"
    "- summary: one plain sentence on how the article leans, or that it shows no lean."
)
_SCORE = {"anyOf": [{"type": "number"}, {"type": "null"}]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["economic", "social", "evidence", "summary"],
    "properties": {
        "economic": _SCORE,
        "social": _SCORE,
        "summary": {"type": "string"},
        "evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["axis", "quote", "why"],
                "properties": {"axis": {"type": "string", "enum": ["economic", "social"]}, "quote": {"type": "string"}, "why": {"type": "string"}},
            },
        },
    },
}


def hide_outlets(text: str) -> str:
    return _OUTLET.sub("[outlet]", text)


def label(economic: float | None, social: float | None) -> str | None:
    scores = [s for s in (economic, social) if s is not None]
    if not scores:
        return None
    mean = sum(scores) / len(scores)
    return "left" if mean < -CUT else "right" if mean > CUT else "centre"


def _clamp(v) -> float | None:
    return None if v is None else max(-2, min(2, v))


def estimate(title: str, text: str, call=rewrite._call) -> dict | None:
    """{economic, social, label, summary, evidence}; None when Claude declines."""
    body = hide_outlets(text[:MAX_CHARS])
    raw = call(SYSTEM, [{"role": "user", "content": f"Headline: {hide_outlets(title)}\n\n{body}"}], SCHEMA)
    if not raw:
        return None
    obj = rewrite._json(raw)
    economic, social = _clamp(obj.get("economic")), _clamp(obj.get("social"))
    return {
        "economic": economic,
        "social": social,
        "label": label(economic, social),
        "summary": obj.get("summary", ""),
        # Evidence must be the article's own words; a span Claude paraphrased is dropped.
        "evidence": [e for e in obj.get("evidence", []) if e.get("quote", "").strip() and e["quote"] in text],
    }
