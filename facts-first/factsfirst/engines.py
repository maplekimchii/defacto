"""Sentence classifiers. The local engine runs newsChecker's two fine-tuned models."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

OPINIONS = ("factual", "somewhat", "opinionated")  # index order of newsChecker's exp2_opinion label_map

NEWSCHECKER_DIR = Path(
    os.environ.get("NEWSCHECKER_DIR", Path.home() / "Documents/Dev/news-checker/newsChecker")
)


@dataclass
class Labels:
    biased_prob: float
    opinion: str
    opinion_probs: dict[str, float] = field(default_factory=dict)


def pick_device() -> str:
    import torch

    if torch.backends.mps.is_available():
        return "mps"
    return "cuda" if torch.cuda.is_available() else "cpu"


def to_labels(biased_probs: list[float], opinion_probs: list[list[float]]) -> list[Labels]:
    out = []
    for b, ops in zip(biased_probs, opinion_probs, strict=True):
        probs = dict(zip(OPINIONS, ops, strict=True))
        out.append(Labels(biased_prob=b, opinion=max(probs, key=probs.get), opinion_probs=probs))
    return out


class LocalEngine:
    name = "local"

    def __init__(self, binary_dir: str | Path, opinion_dir: str | Path, batch_size: int = 32):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.device = pick_device()
        self.batch_size = batch_size
        self.tok = AutoTokenizer.from_pretrained(str(binary_dir))
        self.binary = AutoModelForSequenceClassification.from_pretrained(str(binary_dir)).to(self.device).eval()
        self.opinion = AutoModelForSequenceClassification.from_pretrained(str(opinion_dir)).to(self.device).eval()

    @classmethod
    def from_env(cls) -> LocalEngine:
        return cls(
            NEWSCHECKER_DIR / "models/exp1_binary",
            NEWSCHECKER_DIR / "models/exp2_opinion/checkpoint-393",
        )

    def _probs(self, model, sentences: list[str]) -> list[list[float]]:
        import torch

        out: list[list[float]] = []
        with torch.no_grad():
            for i in range(0, len(sentences), self.batch_size):
                enc = self.tok(
                    sentences[i : i + self.batch_size],
                    truncation=True,
                    padding=True,
                    max_length=128,
                    return_tensors="pt",
                ).to(self.device)
                out += torch.softmax(model(**enc).logits, dim=-1).cpu().tolist()
        return out

    def classify(self, sentences: list[str]) -> list[Labels]:
        if not sentences:
            return []
        biased = [p[1] for p in self._probs(self.binary, sentences)]
        return to_labels(biased, self._probs(self.opinion, sentences))
