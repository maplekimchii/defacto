"""defacto analyze server.

    uv run uvicorn factsfirst.server:app --port 8000
"""

from __future__ import annotations

import functools
import logging
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal

import nltk
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from factsfirst import coverage, direction, feeds, history, lean, photo
from factsfirst import rewrite as claude
from factsfirst.biases import BIAS_TYPES
from factsfirst.jev import JevEngine, JevError
from factsfirst.marks import build_marks, rating
from factsfirst.quotes import inside, quote_spans, quoted_share
from factsfirst.rewrite import has_key, rewrite
from factsfirst.swap import swap_tests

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


def wording(text: str, classify) -> dict:
    """{loaded, opinion}: the share of the writer's own sentences the local model flags as biased, and the
    share it does not label factual (mostly-quote sentences are the speaker's, so they are left out).
    Both None for a text too short to say."""
    own = [s for s in split_sentences(text)[:MAX_SENTENCES] if quoted_share(s, quote_spans(s)) < MOSTLY_QUOTE]
    if len(own) < 5:
        return {"loaded": None, "opinion": None}
    labels = classify(own)
    return {"loaded": round(sum(lab.biased_prob >= FLAG for lab in labels) / len(own), 3),
            "opinion": round(sum(lab.opinion != "factual" for lab in labels) / len(own), 3)}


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

    try:  # scored with the local model whichever engine labelled the article
        swaps = swap_tests(sentences, rw.swap, app.state.local.classify) if rw and rw.swap else {}
    except Exception as e:
        log.warning("swap tests failed: %s", e)
        swaps = {}

    out_sentences = [
        {
            "id": i,
            "text": s,
            "biased_prob": round(labels[i].biased_prob, 4),
            "opinion": labels[i].opinion,
            "opinion_probs": {k: round(v, 4) for k, v in labels[i].opinion_probs.items()},
            "loaded": [asdict(w) for w in loaded.get(i, [])],
            "quoted": round(share[i], 2),
            "swap": swaps.get(i),  # name-swap and flip test results, when the score moved (swap.py)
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


def _read_all(urls: list[str]) -> list[dict]:
    with ThreadPoolExecutor(coverage.MAX_ARTICLES) as pool:
        return [coverage.labelled(a) for a in pool.map(coverage.fetch_article, urls[:coverage.MAX_ARTICLES]) if a]


def _others(url: str, query: str) -> list[dict]:
    """Other outlets' articles on the same story: from the RSS feed's story when the article is in one, else a news search."""
    return _read_all([i["url"] for i in feeds.story_for(url)]) or coverage.gather(" ".join(query.split()[:12]), url)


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
            others = _others(req.url, req.query or req.title)
        if not others:
            return {**empty, "message": "No other coverage found."}
        out = coverage.compare({"title": req.title, "text": req.text, "url": req.url}, others)
    except Exception as e:  # search blocked, Claude down, bad JSON
        log.warning("coverage failed: %s", e)
        return {**empty, "message": "Other coverage is unavailable right now."}
    return out if out["articles"] else {**out, "message": "Found other articles, but none on the same event."}


class LeanRequest(BaseModel):
    title: str = ""
    text: str = ""  # empty: the server reads the article at `url` itself (the app has only a link)
    url: str = ""  # empty for pasted text: nothing is added to the reading history
    background: bool = False  # sent by the extension for an article the reader merely opened, not one they analyzed


@app.post("/lean")
def article_lean(req: LeanRequest) -> dict:
    """Where the article leans, from its text with outlet names hidden. Fails soft, like /coverage."""
    if req.background:
        # Only when the reader switched it on, only for outlets in the table, and once per article.
        if not feeds.settings()["background"]:
            return {"skipped": "off"}
        if not coverage.lean(req.url):
            return {"skipped": "unknown outlet"}
        if any(e["url"] == req.url.split("#")[0] and e.get("at_lean") for e in history.entries()):
            return {"skipped": "already read"}
    # An article already scored (for the outlet chart, or read before) keeps its estimate: one Claude call per article.
    url = req.url.split("#")[0]
    known = feeds.leans().get(url) or next((e for e in history.entries() if e["url"] == url and e.get("at_lean")), None)
    if known and not req.text.strip():
        out = {"summary": "", **{k: known.get(k) for k in ("economic", "social", "label", "loaded", "opinion", "local", "local_label")}}
        history.record({"url": url, "title": known.get("title") or req.title, **out, "at_lean": int(time.time())})
        return out
    try:
        title, text = req.title, req.text
        if not text.strip():
            article = coverage.fetch_article(req.url) if req.url else None
            if not article:
                return {"message": "Could not read that page as an article."}
            title, text = article["title"], article["text"]
    except Exception as e:
        log.warning("lean failed: %s", e)
        return {"message": "Lean estimate is unavailable right now."}
    # What this machine reads on its own comes first, so it still answers when Claude does not.
    own = wording(text, lambda own: app.state.local.classify(own)) | direction.read(text)
    try:
        out = lean.estimate(title, text)
    except Exception as e:
        log.warning("lean failed: %s", e)
        return {"message": "Lean estimate is unavailable right now.", **own}
    if out is None:
        return {"message": "No lean estimate for this article.", **own}
    out |= own
    if req.url.startswith("http"):
        history.record({"url": req.url, "title": title, **out, "at_lean": int(time.time())})
    return out


class Settings(BaseModel):
    background: bool  # estimate the lean of every article the reader opens on a known outlet


@app.get("/settings")
def get_settings() -> dict:
    return feeds.settings()


@app.post("/settings")
def set_settings(req: Settings) -> dict:
    feeds.save_settings(req.model_dump())
    return feeds.settings()


class ArticleRequest(BaseModel):
    url: str
    quick: bool = False  # the text only, at once; the app asks again for the marks


ANALYSES: dict[str, dict] = {}  # url -> its analysis; same life as ARTICLES
ARTICLES: dict[str, dict] = {}  # url -> article read for the app; ponytail: grows until restart, LRU if a session runs for days


@app.post("/article")
def read_article(req: ArticleRequest) -> dict:
    """One outlet's article for reading inside the app: its text analyzed like a page, grouped in its own paragraphs."""
    try:
        art = ARTICLES.get(req.url) or coverage.fetch_article(req.url)
    except Exception as e:
        log.warning("article failed: %s", e)
        art = None
    if not art:
        return {"message": "Could not read that page as an article."}
    ARTICLES[req.url] = art
    if req.quick:
        analysis = {"sentences": [{"text": s, "marks": []} for s in split_sentences(art["text"])[:MAX_SENTENCES]]}
    else:  # analyzed once per article: the neutral rewording is a Claude call
        analysis = ANALYSES.get(req.url) or analyze(AnalyzeRequest(title=art["title"], text=art["text"]))
        ANALYSES[req.url] = analysis
    paragraphs, n = [], 0
    for line in art["text"].splitlines():
        count = len(split_sentences(line))
        ids = [i for i in range(n, n + count) if i < len(analysis["sentences"])]
        n += count
        # The page's own furniture is not the article: its repeated headline, "- Published", a byline stub.
        if ids and line.strip() != art["title"].strip() and len(line.split()) >= 4:
            paragraphs.append(ids)
    return {"article": {k: v for k, v in coverage.labelled(art).items() if k != "text"}, "analysis": analysis, "paragraphs": paragraphs, "quick": req.quick}


class PhotoRequest(BaseModel):
    image_url: str
    caption: str = ""
    alt: str = ""
    title: str = ""


@app.post("/photo")
def lead_photo(req: PhotoRequest) -> dict:
    """How the lead photo shows its subject. {} when there is nothing to say; never a 500."""
    try:
        return photo.describe(req.image_url, req.caption, req.alt, req.title) or {}
    except Exception as e:
        log.warning("photo failed: %s", e)
        return {}


class PostsRequest(BaseModel):
    texts: list[str] = Field(max_length=40)


POST_CACHE: dict[str, list[dict]] = {}  # post text -> marks; ponytail: grows until restart, LRU if a session ever runs for days


@app.post("/posts")
def posts(req: PostsRequest) -> dict:
    """Loaded phrases in social posts, judged by Claude alone (posts are not news sentences, so the
    local model is not used). Experimental: accuracy on posts is unmeasured."""
    new = [t for t in dict.fromkeys(req.texts) if t not in POST_CACHE]
    try:
        if new:
            found = claude.detect(new)
            for i, t in enumerate(new):
                POST_CACHE[t] = build_marks(t, [], found.get(i, []), [])
    except Exception as e:
        log.warning("posts failed: %s", e)
        return {"marks": [POST_CACHE.get(t, []) for t in req.texts], "message": "Post scanning is unavailable right now."}
    return {"marks": [POST_CACHE[t] for t in req.texts]}


class RatingRequest(BaseModel):
    url: str
    title: str = ""
    yours: int = Field(ge=1, le=5)  # the reader's answer to "how biased is this article?", given before the marks show
    defacto: int = Field(ge=1, le=5)


@app.post("/rating")
def reader_rating(req: RatingRequest) -> dict:
    history.record(req.model_dump())
    return {"ok": True}


GUESS_CLEAR = 0.75  # how far from the middle an article's lean must be to be a fair question
GUESS_TRIES = 6


def _passage(text: str, least: int = 350, most: int = 900) -> str:
    """The opening of an article, whole paragraphs until it is long enough to judge, with outlet names hidden."""
    out = ""
    for p in (p.strip() for p in text.split("\n") if len(p.strip()) >= 80):  # shorter lines are headings, bylines and datelines
        out = f"{out}\n\n{p}".strip()
        if len(out) >= least:
            break
    return lean.hide_outlets(out if len(out) <= most else out[:most].rsplit(" ", 1)[0] + "…")


@app.get("/guess")
def guess(skip: str = "") -> dict:
    """A passage from an article whose lean is clear, at an outlet rated on that same side, for the reader to say
    which side wrote it before the outlet is shown. `skip`: addresses already asked, separated by spaces. Fails soft with a message."""
    table = {o["name"]: o["lean"] for o in coverage.OUTLETS}
    asked = set(skip.split())
    tilt = lambda e: feeds._mean([e.get("economic"), e.get("social")])  # noqa: E731
    clear = [(url, e) for url, e in feeds.leans().items() if url not in asked and e.get("label") in ("left", "right") and e["label"] == table.get(e["outlet"]) and abs(tilt(e) or 0) >= GUESS_CLEAR]
    for url, e in random.sample(clear, min(GUESS_TRIES, len(clear))):
        try:
            art = ARTICLES.get(url) or coverage.fetch_article(url)
        except Exception:
            art = None
        if art:
            ARTICLES[url] = art
            return {"url": url, "title": art["title"] or e.get("title", ""), "text": _passage(art["text"]), "outlet": e["outlet"], "rating": table.get(e["outlet"]),
                    "label": e["label"], "tilt": tilt(e), "loaded": e.get("loaded")}
    return {"message": "No article to guess right now."}


@app.get("/history")
def reading_history() -> dict:
    return {"articles": history.entries()}


@app.delete("/history")
def delete_history() -> dict:
    history.clear()
    feeds._save("served.json", [])
    return {"ok": True}


class BriefRequest(BaseModel):
    url: str = ""  # one article: its story in the feed, else other outlets are searched for
    urls: list[str] = []  # a story from the feed: these articles, no search


def _story(req: BriefRequest) -> BriefRequest:
    """A link to an article that is in a feed story asks for that story: one rewrite, however it was opened."""
    return req if req.urls or not req.url else BriefRequest(url=req.url, urls=feeds.story_urls(req.url))


def _with_others(out: dict, urls: list[str]) -> dict:
    """The brief plus `others`: outlets covering the story whose article is not in it (unreadable, or on a different event)."""
    used = {a["url"] for a in out["articles"]}
    titles = {i["url"]: i["title"] for i in feeds.feed()["items"]}
    others = [{"outlet": coverage.outlet(u), "lean": coverage.lean(u), "url": u, "title": titles.get(u, "")} for u in urls if u not in used]
    return {**out, "others": others}


@app.post("/brief")
def brief(req: BriefRequest) -> dict:
    """One neutral brief from several outlets' articles, each sentence with who reported it."""
    # A story is written once: the saved copy makes it the same on every visit.
    req = _story(req)
    key = feeds.brief_key(req.urls or [req.url])
    saved = feeds._load("briefs.json", {})
    if key in saved:
        return _with_others(saved[key], req.urls)
    try:
        if req.urls:
            articles = _read_all(req.urls)
        else:
            first = coverage.fetch_article(req.url)
            if not first:
                return {"message": "Could not read that page as an article."}
            articles = [coverage.labelled(first), *_others(req.url, first["title"])]
        if not articles:
            return {"message": "Could not read any of those articles."}
        out = coverage.brief(articles)
    except Exception as e:
        log.warning("brief failed: %s", e)
        return {"message": "The brief is unavailable right now."}
    if not out:
        return {"message": "No brief for this story."}
    with WRITING:
        feeds._save("briefs.json", {**feeds._load("briefs.json", {}), key: out})
    return _with_others(out, req.urls)


MIN_SLANT = 5  # a brief shorter than this is a stub: nothing to reframe


@app.post("/brief/slants")
def brief_slants(req: BriefRequest) -> dict:
    """The saved brief as left- and right-leaning outlets would tell it (coverage.SLANTS). Written once, then saved
    with the brief. Versions saved in an older shape are written again; when that fails, the older ones are sent."""
    req = _story(req)
    key = feeds.brief_key(req.urls or [req.url])
    saved = feeds._load("briefs.json", {}).get(key)
    if not saved or len(saved["sentences"]) < MIN_SLANT:
        return {"slants": {}}
    if coverage.slanted(saved):
        return {"slants": saved["slants"]}
    try:
        with ThreadPoolExecutor(len(coverage.SLANTS)) as pool:
            slants = dict(zip(coverage.SLANTS, pool.map(lambda side: coverage.slant(saved, side), coverage.SLANTS)))
    except Exception as e:
        log.warning("slants failed: %s", e)
        _pause(e)
        return {"slants": saved.get("slants") or {}}
    if not all(slants.values()):  # all four or none: the slider has no gaps
        return {"slants": saved.get("slants") or {}}
    with WRITING:
        briefs = feeds._load("briefs.json", {})
        feeds._save("briefs.json", {**briefs, key: {**briefs.get(key, saved), "slants": slants}})
    return {"slants": slants}


WRITING = threading.Lock()  # one writer at a time for the saved rewrites
BUSY = {"refresh": False, "prepare": False}
STALE = 30 * 60
PAUSE = {"until": 0.0, "why": ""}  # after a failed Claude call (no credit, no network), background writing waits this long
RETRY_AFTER = 10 * 60


def _pause(e: Exception) -> str:
    """Hold background writing for a while, and say why in words the reader can act on."""
    broke = "402" in str(e) or "credit" in str(e).lower()
    PAUSE.update(until=time.time() + RETRY_AFTER, why="The Claude account has no credit left, so nothing new can be written." if broke else "Claude could not be reached, so nothing new can be written.")
    return PAUSE["why"]
PREPARE = 14  # top stories rewritten ahead of the reader, so the feed can tease them and they open at once


def _todo() -> list[list[str]]:
    """Top stories whose rewrite, or its slanted versions, is not written yet."""
    saved = feeds._load("briefs.json", {})

    def done(urls: list[str]) -> bool:
        b = saved.get(feeds.brief_key(urls))
        return bool(b and "standout" in b and (coverage.slanted(b) or len(b["sentences"]) < MIN_SLANT))

    return [c["urls"] for c in _cards()[:PREPARE] if not done(c["urls"])]


def _standout(key: str) -> None:
    """Save which single-outlet fact of a saved brief matters most (coverage.standout), once."""
    saved = feeds._load("briefs.json", {}).get(key)
    if not saved or "standout" in saved or not saved.get("sentences"):
        return
    try:
        pick = coverage.standout(saved)
    except Exception as e:
        log.warning("standout failed: %s", e)
        _pause(e)
        return
    with WRITING:
        briefs = feeds._load("briefs.json", {})
        feeds._save("briefs.json", {**briefs, key: {**briefs.get(key, saved), "standout": pick}})


def _prepare() -> None:
    """Write the rewrites of the top stories, and their slanted versions, before the reader opens them."""
    if BUSY["prepare"]:
        return
    BUSY["prepare"] = True

    def one(urls: list[str]) -> None:
        brief(BriefRequest(urls=urls))
        _standout(feeds.brief_key(urls))
        brief_slants(BriefRequest(urls=urls))

    try:
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one, _todo()))
    finally:
        BUSY["prepare"] = False


def _refresh() -> None:
    if BUSY["refresh"]:
        return
    BUSY["refresh"] = True
    try:
        feeds.refresh()
    except Exception as e:
        log.warning("feed refresh failed: %s", e)
        _pause(e)
    finally:
        BUSY["refresh"] = False
    _prepare()


def _cards() -> list[dict]:
    f, saved = feeds.feed(), feeds._load("briefs.json", {})
    return [feeds.card(s, [f["items"][n] for n in s["items"]], saved) for s in f["stories"]]


@app.get("/feed")
def story_feed() -> dict:
    """Stories several outlets cover right now, from the outlets' own RSS feeds."""
    f = feeds.feed()
    # Keep itself fresh: an old feed is pulled again, and missing rewrites are written, while the reader looks at this one.
    if has_key() and time.time() > PAUSE["until"] and not (BUSY["refresh"] or BUSY["prepare"]):
        if f["at"] and time.time() - f["at"] > STALE:
            threading.Thread(target=_refresh, daemon=True).start()
        elif _todo():
            threading.Thread(target=_prepare, daemon=True).start()
    out = {"at": f["at"], "stories": _cards(), "working": BUSY["refresh"] or BUSY["prepare"]}
    return {**out, "message": PAUSE["why"]} if time.time() < PAUSE["until"] else out


@app.post("/feed/refresh")
def refresh_feed() -> dict:
    try:
        feeds.refresh()
    except Exception as e:
        log.warning("feed refresh failed: %s", e)
        return {**story_feed(), "message": _pause(e)}
    return story_feed()


@app.get("/outlets")
def outlets() -> list[dict]:
    """The outlet table, for the extension to recognise news links on feeds like Google News and X."""
    return [{k: o[k] for k in ("domain", "name", "lean")} for o in coverage.OUTLETS]


class ServedItem(BaseModel):
    url: str = ""
    outlet: str = ""  # when the feed shows the outlet's name and hides the link (Google News)
    title: str


class ServedRequest(BaseModel):
    surface: str  # the feed's site: news.google.com, x.com, ...
    items: list[ServedItem]


@app.post("/served")
def record_served(req: ServedRequest) -> dict:
    """Headlines a personalised feed showed the reader: which outlets an algorithm puts in front of them."""
    if not feeds.settings()["background"]:
        return {"kept": 0}
    names = {o["name"].lower(): o for o in coverage.OUTLETS}
    with WRITING:
        shown = feeds.served()
        have = {(e["surface"], e["outlet"], e["title"]) for e in shown}
        kept = 0
        for i in req.items:
            row = coverage._row(i.url) if i.url else names.get(i.outlet.strip().lower())
            title = " ".join(i.title.split())[:200]
            if row and title and (req.surface, row["name"], title) not in have:
                have.add((req.surface, row["name"], title))
                shown.append({"surface": req.surface, "outlet": row["name"], "lean": row["lean"], "title": title, "at": int(time.time())})
                kept += 1
        if kept:
            feeds._save("served.json", shown[-5000:])
    return {"kept": kept}


@app.get("/served")
def served() -> dict:
    """What each feed showed the reader, beside what the outlets published and what the reader opened."""
    split = lambda rows: {side: sum(r.get("lean") == side for r in rows) for side in coverage.LEANS}
    opened = [{"lean": coverage.lean(e["url"])} for e in history.entries()]
    items = feeds.feed()["items"]
    return {"surfaces": feeds.served_summary(feeds.served()), "published": split(items), "outlets": len({i["outlet"] for i in items}), "opened": split(opened)}


@app.get("/chart")
def chart(kind: str | None = None) -> dict:
    """Outlet dots (mean lean of each outlet's recent articles) and the reader's dot (mean of what they analyzed).
    `kind` "news" or "opinion" counts only that kind of article at each outlet (coverage.kind)."""
    table = {o["name"]: o["lean"] for o in coverage.OUTLETS}
    read = history.entries()
    dots = feeds.positions(feeds.leans(), kind if kind in feeds.KINDS else None)
    choice = feeds.story_choice()
    return {
        "outlets": [{**p, "lean": table.get(p["outlet"]), "choice": choice.get(p["outlet"])} for p in dots],
        "reader": feeds.position(read),
        "articles": [{**e, "tilt": feeds._mean([e.get("economic"), e.get("social")]), "lean": table.get(e["outlet"])} for e in read],
        "agreement": feeds.agreement(dots, table),
        "agreement_local": feeds.agreement(dots, table, key="local"),
    }


# The app is built with the extension (extension/dist/app.html) and served here so its API calls are same-origin.
APP_DIST = Path(__file__).parent.parent / "extension" / "dist"


@app.get("/app")
def app_page():
    page = APP_DIST / "app.html"
    if not page.exists():
        return PlainTextResponse("The app is not built yet. Run: cd extension && npm install && npm run build", status_code=503)
    return FileResponse(page)


app.mount("/assets", StaticFiles(directory=APP_DIST / "assets", check_dir=False), name="assets")
