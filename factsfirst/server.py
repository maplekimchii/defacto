"""defacto analyze server.

    uv run uvicorn factsfirst.server:app --port 8000
"""

from __future__ import annotations

import functools
import logging
import os
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Literal

import nltk
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from factsfirst import coverage
from factsfirst.biases import BIAS_TYPES
from factsfirst.jev import JevEngine, JevError
from factsfirst.marks import build_marks, rating
from factsfirst.quotes import inside, quote_spans, quoted_share
from factsfirst.rewrite import has_key, rewrite

MAX_SENTENCES = 150
MOSTLY_QUOTE = 0.6  # share of a sentence inside quotes above which it is the speaker's, not the writer's
SHAP_SENTENCES = 5  # most biased flagged sentences explained per article
FLAG = 0.5


def _ensure_punkt() -> None:
    try:
        nltk.data.find("tokenizers/punkt_tab")
    except LookupError:
        nltk.download("punkt_tab", quiet=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_punkt()
    if not hasattr(app.state, "local"):  # tests inject stubs first
        from factsfirst.engines import LocalEngine
        from factsfirst.highlight import Highlighter

        app.state.local = LocalEngine.from_env()
        app.state.highlighter = Highlighter.from_env()
        app.state.local.classify(["Warm-up sentence."])
    yield


log = logging.getLogger("factsfirst")
app = FastAPI(title="defacto", lifespan=lifespan)


class AnalyzeRequest(BaseModel):
    title: str = ""
    text: str
    engine: Literal["local", "jev"] = "local"


def split_sentences(text: str) -> list[str]:
    # Line breaks end sentences: headlines and captions have no final period.
    blocks = (" ".join(line.split()) for line in text.splitlines())
    return [s.strip() for b in blocks for s in _punkt().tokenize(b) if len(s.strip()) > 1]


NEWS_ABBREVS = {"sen", "rep", "gov", "lt", "gen", "atty", "sgt", "col", "capt", "cmdr", "adm", "supt", "sec", "pres", "rev", "hon"}


@functools.cache
def _punkt():
    from nltk.tokenize.punkt import PunktTokenizer

    tok = PunktTokenizer("english")
    tok._params.abbrev_types.update(NEWS_ABBREVS)  # punkt misses some titles news copy uses
    return tok


def disagreements(sentences: list[dict], claims: list[dict] | None) -> list[int]:
    if not claims:
        return []
    used = {i for c in claims for i in c["source_ids"]}
    return sorted(s["id"] for s in sentences if s["biased_prob"] >= FLAG and s["id"] in used)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "llm": has_key(), "jev": bool(os.environ.get("TYPESAFE_API_KEY"))}


@app.post("/analyze")
def analyze(req: AnalyzeRequest) -> dict:
    t0 = time.time()
    sentences = split_sentences(req.text)
    if not sentences:
        raise HTTPException(400, "no sentences")
    truncated = len(sentences) > MAX_SENTENCES
    sentences = sentences[:MAX_SENTENCES]

    if req.engine == "jev":
        try:
            labels = JevEngine.from_env().classify(sentences)
        except JevError as e:
            code = 503 if "not set" in str(e) else 502
            raise HTTPException(code, str(e)) from e
    else:
        labels = app.state.local.classify(sentences)

    spans = [quote_spans(s) for s in sentences]
    share = [quoted_share(s, sp) for s, sp in zip(sentences, spans)]
    # Explain the writer's own sentences first; mostly-quote sentences only if budget remains.
    flagged = sorted(
        (i for i, lab in enumerate(labels) if lab.biased_prob >= FLAG),
        key=lambda i: (share[i] >= MOSTLY_QUOTE, -labels[i].biased_prob),
    )[:SHAP_SENTENCES]
    loaded = {i: app.state.highlighter.loaded_words(sentences[i]) for i in flagged}
    for i, words in loaded.items():
        for w in words:
            w.quoted = inside(spans[i], w.start, w.end)

    try:
        rw = rewrite(req.title, sentences, labels, loaded)
    except Exception as e:  # LLM down, rate-limited or bad JSON: keep the classifier result
        log.warning("rewrite failed: %s", e)
        rw = None
    for i, words in loaded.items():
        for w in words:
            w.neutral = None if w.quoted or not rw else rw.neutral.get(i, {}).get(w.word)

    out_sentences = [
        {
            "id": i,
            "text": s,
            "biased_prob": round(labels[i].biased_prob, 4),
            "opinion": labels[i].opinion,
            "opinion_probs": {k: round(v, 4) for k, v in labels[i].opinion_probs.items()},
            "loaded": [asdict(w) for w in loaded.get(i, [])],
            "quoted": round(share[i], 2),
            "bias": [{**b, "label": BIAS_TYPES[b["type"]][0]} for b in (rw.bias.get(i, []) if rw else [])],
            # What the page marks: model words and Claude's spans, merged (see marks.py).
            "marks": build_marks(s, loaded.get(i, []), rw.bias.get(i, []) if rw else [], spans[i], llm=rw is not None),
        }
        for i, s in enumerate(sentences)
    ]
    claims = rw.claims if rw else None
    return {
        "engine": req.engine,
        "truncated": truncated,
        "headline": {"original": req.title, "neutral": rw.headline if rw else None},
        "sentences": out_sentences,
        "claims": claims,
        "disagreements": disagreements(out_sentences, claims),
        # Bias the AI found that the classifier did not flag (framing without loaded words).
        "sourcing": rw.sourcing if rw else None,
        "ai_only": [s["id"] for s in out_sentences if s["bias"] and s["biased_prob"] < FLAG],
        "rating": rating(out_sentences),
        "seconds": round(time.time() - t0, 2),
    }


class CoverageRequest(BaseModel):
    title: str = ""
    text: str
    url: str = ""
    compare_url: str | None = None  # the reader pasted an article to compare with: skip the search
    query: str = ""  # search words; the neutral headline when there is one


@app.post("/coverage")
def other_coverage(req: CoverageRequest) -> dict:
    """The same story at other outlets, and which claims each reports. Fails soft: a message, never a 500."""
    empty = {"articles": [], "shared": [], "only_here": [], "not_here": []}
    try:
        if req.compare_url:
            article = coverage.fetch_article(req.compare_url)
            if not article:
                return {**empty, "message": "Could not read that page as an article."}
            others = [coverage.labelled(article)]
        else:
            others = coverage.gather(" ".join((req.query or req.title).split()[:12]), req.url)
        if not others:
            return {**empty, "message": "No other coverage found."}
        out = coverage.compare({"title": req.title, "text": req.text, "url": req.url}, others)
    except Exception as e:  # search blocked, Claude down, bad JSON
        log.warning("coverage failed: %s", e)
        return {**empty, "message": "Other coverage is unavailable right now."}
    return out if out["articles"] else {**out, "message": "Found other articles, but none on the same event."}
