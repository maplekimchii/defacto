"""Quoted speech in a sentence: a speaker's words, not the writer's. Never reworded, and
not counted as the outlet's bias. Single-word "scare quotes" are the writer's, so they are
not treated as quotes.

Sentence splitting can cut a long quote in two, so an opening mark with no close runs to the
end of the sentence, and a closing mark with no opening runs from the start.
"""

from __future__ import annotations

OPEN, CLOSE, STRAIGHT = "“", "”", '"'


def _is_closer(text: str, i: int, is_open: bool) -> bool:
    ch = text[i]
    if ch == CLOSE:
        return True
    if ch == OPEN:
        return False
    # Straight quote: closes an open quote, or (with none open) sits after a word, before space/end.
    after = text[i + 1] if i + 1 < len(text) else " "
    return is_open or (i > 0 and not text[i - 1].isspace() and (after.isspace() or after in ".,;:!?"))


def quote_spans(text: str) -> list[tuple[int, int]]:
    spans, start = [], None
    for i, ch in enumerate(text):
        if ch not in (OPEN, CLOSE, STRAIGHT):
            continue
        if _is_closer(text, i, start is not None):
            spans.append((0 if start is None else start, i + 1))
            start = None
        elif start is None:
            start = i
    if start is not None:
        spans.append((start, len(text)))
    # Drop single-word scare quotes ("so-called 'reform'").
    return [(a, b) for a, b in spans if len(text[a:b].strip(OPEN + CLOSE + STRAIGHT + " .,;:!?").split()) > 1]


def quoted_share(text: str, spans: list[tuple[int, int]]) -> float:
    return sum(b - a for a, b in spans) / len(text) if text else 0.0


def inside(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(a <= start and end <= b for a, b in spans)
