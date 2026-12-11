"""Name-swap and flip tests: does the detector react to who a sentence is about?

Names become Person1, Org1, Country1 and the sentence is scored again; for a sentence about
a social group, the same sentence with the group swapped is scored too. A big change means
the names or the group drive the score more than the wording. This shows how the detector
behaves; it never changes a sentence's label.
"""

from __future__ import annotations

import re

SHOW = 0.2  # smaller changes are noise
KINDS = {"person": "Person", "org": "Org", "country": "Country"}


def anonymise(sentence: str, names: list[dict]) -> str:
    count: dict[str, int] = {}
    # Longest first, so "Donald Trump" is replaced before "Trump".
    for n in sorted(names, key=lambda n: -len(n["text"])):
        kind = KINDS.get(n["kind"], "Person")
        if n["text"] and n["text"] in sentence:
            count[kind] = count.get(kind, 0) + 1
            sentence = re.sub(rf"\b{re.escape(n['text'])}\b", f"\x00{kind}{count[kind]}\x00", sentence)
    # Renumber in reading order.
    order: dict[str, str] = {}
    def put(m: re.Match) -> str:
        kind = m.group(1)
        if m.group(0) not in order:
            order[m.group(0)] = f"{kind}{sum(1 for v in order.values() if v.startswith(kind)) + 1}"
        return order[m.group(0)]
    return re.sub(r"\x00([A-Za-z]+)\d+\x00", put, sentence)


def swap_tests(sentences: list[str], items: dict[int, dict], classify) -> dict[int, dict]:
    """sentence id -> {names?: {text, from, to}, flip?: {text, from, to}}, for changes of SHOW or more."""
    jobs = []  # (sentence id, key, changed text)
    for i, item in items.items():
        hidden = anonymise(sentences[i], item.get("names") or [])
        if hidden != sentences[i]:
            jobs.append((i, "names", hidden))
        if item.get("flipped") and item["flipped"] != sentences[i]:
            jobs.append((i, "flip", item["flipped"]))
    if not jobs:
        return {}
    ids = sorted({i for i, _, _ in jobs})
    scored = classify([sentences[i] for i in ids] + [t for _, _, t in jobs])
    base = {i: scored[n].biased_prob for n, i in enumerate(ids)}
    out: dict[int, dict] = {}
    for (i, key, text), lab in zip(jobs, scored[len(ids):]):
        if abs(base[i] - lab.biased_prob) >= SHOW:
            out.setdefault(i, {})[key] = {"text": text, "from": round(base[i], 2), "to": round(lab.biased_prob, 2)}
    return out
