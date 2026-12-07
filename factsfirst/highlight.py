"""Loaded words: SHAP attributions on the binary model, merged back into whole words."""

from __future__ import annotations

import re
from dataclasses import dataclass

from factsfirst.engines import NEWSCHECKER_DIR, pick_device

WORD = re.compile(r"[\w'’-]+")
# Function words carry SHAP weight from position, not meaning; never show them as loaded.
FUNCTION_WORDS = set(
    "a an the and or but if of to in on at by for with from as is are was were be been being "
    "it its this that these those he she they we you i his her their our your who whom which "
    "what not no so than then there here has have had do does did will would can could should "
    "may might must about into over after before up down out off".split()
)


@dataclass
class LoadedWord:
    word: str
    start: int
    end: int
    score: float
    neutral: str | None = None
    quoted: bool = False  # inside quoted speech: the speaker's word, never reworded


def merge_tokens(text: str, tokens: list[str], values: list[float]) -> list[LoadedWord]:
    """Sum subword token scores into the words of `text`; offsets index into `text`."""
    spans = [m.span() for m in WORD.finditer(text)]
    scores = [0.0] * len(spans)
    hit = [False] * len(spans)
    cursor = 0
    for tok, val in zip(tokens, values, strict=False):
        piece = tok.replace("▁", " ").strip()
        if not piece:
            continue
        at = text.find(piece, cursor)
        if at < 0:
            continue
        cursor = at + len(piece)
        for i, (s, e) in enumerate(spans):
            if s <= at < e or (at <= s < cursor):
                scores[i] += float(val)
                hit[i] = True
                break
    return [
        LoadedWord(word=text[s:e], start=s, end=e, score=scores[i])
        for i, (s, e) in enumerate(spans)
        if hit[i]
    ]


def content_words(words: list[LoadedWord]) -> list[LoadedWord]:
    return [w for w in words if w.word.lower() not in FUNCTION_WORDS]


class Highlighter:
    def __init__(self, binary_dir, max_evals: int = 64):  # 64: ~0.8 s/sentence on M5, same top words as 128
        import shap
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

        device = pick_device()
        pipe = pipeline(
            "text-classification",
            model=AutoModelForSequenceClassification.from_pretrained(str(binary_dir)),
            tokenizer=AutoTokenizer.from_pretrained(str(binary_dir)),
            device=torch.device(device),
            top_k=None,
            truncation=True,
            max_length=128,
        )
        self.explainer = shap.Explainer(pipe)
        self.max_evals = max_evals
        names = list(self.explainer.output_names or [])
        self.cls = next((names.index(n) for n in ("biased", "LABEL_1") if n in names), 1)

    @classmethod
    def from_env(cls) -> Highlighter:
        return cls(NEWSCHECKER_DIR / "models/exp1_binary")

    def loaded_words(self, text: str, top_k: int = 3) -> list[LoadedWord]:
        sv = self.explainer([text], max_evals=self.max_evals, silent=True)
        words = merge_tokens(text, [str(t) for t in sv.data[0]], list(sv.values[0][:, self.cls]))
        return sorted((w for w in content_words(words) if w.score > 0), key=lambda w: -w.score)[:top_k]
