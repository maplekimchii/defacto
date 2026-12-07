"""Jev (TypeSafe) as a sentence classifier: one request per article, two choice questions per sentence.

Request format follows verusiq-demo/ingest/src/verusiq_ingest/jev.py. API: https://docs.typesafe.ai
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from factsfirst.biases import BIAS_TYPES
from factsfirst.engines import OPINIONS, Labels

URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-1.13.0"
BATCH = 20  # sentences per request (40 questions); the API's question limit is undocumented

PLAIN_BIASED = "uses loaded language, partisan framing, dismissive labels or emotional appeals"
TYPES_BIASED = "shows any of these: " + "; ".join(f"{label} ({d})" for label, d in BIAS_TYPES.values())


def bias_criteria(criteria: str = "types") -> dict:
    return {"biased": TYPES_BIASED if criteria == "types" else PLAIN_BIASED, "non-biased": "states information neutrally"}
OPINION_CRITERIA = {
    "factual": "reports verifiable facts only",
    "somewhat": "mixes facts with some opinion or framing",
    "opinionated": "mainly expresses opinion or judgment",
}


class JevError(Exception):
    pass


def build_request(sentences: list[str], criteria: str = "types") -> dict:
    questions = {}
    for i, s in enumerate(sentences):
        questions[f"b{i}"] = {
            "type": "choice",
            "instructions": f"Is this news sentence biased or neutral? Sentence: {s}",
            "criteria": bias_criteria(criteria),
        }
        questions[f"o{i}"] = {
            "type": "choice",
            "instructions": f"How factual is this news sentence? Sentence: {s}",
            "criteria": OPINION_CRITERIA,
        }
    return {"model": MODEL, "state": " ".join(sentences), "questions": questions}


def _prob(answer: dict, key: str) -> float:
    probs = answer.get("probabilities")
    if isinstance(probs, dict) and key in probs:
        return float(probs[key])
    conf = answer.get("confidence")
    conf = 1.0 if conf is None else float(conf)
    return conf if answer.get("choice") == key else 1.0 - conf


def parse_response(resp: dict, n: int) -> list[Labels]:
    answers = resp.get("answers") if isinstance(resp, dict) else None
    if not answers:
        raise JevError(f"Jev returned no answers: {json.dumps(resp)[:200]}")
    out = []
    for i in range(n):
        b, o = answers.get(f"b{i}") or {}, answers.get(f"o{i}") or {}
        if o.get("choice") not in OPINIONS:
            raise JevError(f"Jev gave no opinion answer for sentence {i}")
        probs = o.get("probabilities")
        opinion_probs = (
            {k: float(probs.get(k, 0.0)) for k in OPINIONS}
            if isinstance(probs, dict)
            else {k: (1.0 if o.get("confidence") is None else float(o["confidence"])) if k == o["choice"] else 0.0 for k in OPINIONS}
        )
        out.append(Labels(biased_prob=_prob(b, "biased"), opinion=o["choice"], opinion_probs=opinion_probs))
    return out


class JevEngine:
    name = "jev"

    def __init__(self, key: str | None, timeout: int = 60, criteria: str = "types"):
        if not key:
            raise JevError("TYPESAFE_API_KEY not set")
        self.key, self.timeout, self.criteria = key, timeout, criteria

    @classmethod
    def from_env(cls) -> JevEngine:
        return cls(os.environ.get("TYPESAFE_API_KEY"))

    def classify(self, sentences: list[str]) -> list[Labels]:
        if not sentences:
            return []
        from concurrent.futures import ThreadPoolExecutor

        batches = [sentences[i : i + BATCH] for i in range(0, len(sentences), BATCH)]
        with ThreadPoolExecutor(len(batches)) as pool:
            replies = list(pool.map(self.raw, batches))
        return [lab for b, r in zip(batches, replies) for lab in parse_response(r, len(b))]

    def raw(self, sentences: list[str]) -> dict:
        req = urllib.request.Request(
            URL,
            data=json.dumps(build_request(sentences, self.criteria)).encode(),
            method="POST",
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                resp = json.load(r)
        except urllib.error.HTTPError as e:
            raise JevError(f"Jev HTTP {e.code}: {e.read()[:200]!r}") from e
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            raise JevError(f"Jev unreachable or bad reply: {e}") from e
        return resp
