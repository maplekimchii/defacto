"""Outlets' own RSS feeds: the newest political stories, grouped into stories several outlets
cover, and each outlet's position from the lean of its recent articles.

    uv run --env-file .env python -m factsfirst.feeds --per-outlet 8

pulls every feed, groups the stories (one Claude call) and estimates the lean of each
outlet's newest articles (one Claude call per article, cached by URL). Everything is kept
in DEFACTO_DATA (default ~/.defacto).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.utils import parsedate_to_datetime

from factsfirst import coverage, lean, rewrite
from factsfirst.history import data_dir

MAX_AGE = 3 * 86400
PER_FEED = 25  # newest items kept per outlet
MAX_HEADLINES = 450  # sent to Claude for grouping

_TAG = re.compile(r"<[^>]+>")


def _text(raw: str | None) -> str:
    if not raw:
        return ""
    raw = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", raw, flags=re.S)
    return " ".join(_TAG.sub(" ", html.unescape(_TAG.sub(" ", html.unescape(raw)))).split()).replace(" .", ".")


def _when(raw: str | None) -> int | None:
    if not raw:
        return None
    try:
        return int(parsedate_to_datetime(raw.strip()).timestamp())
    except (TypeError, ValueError):
        try:
            return int(datetime.fromisoformat(raw.strip().replace("Z", "+00:00")).timestamp())
        except ValueError:
            return None


def _field(block: str, *names: str) -> str | None:
    for n in names:
        m = re.search(rf"<{n}(?:\s[^>]*)?>(.*?)</{n}>", block, re.S)
        if m:
            return m.group(1)
    return None


_IMAGE = [
    re.compile(r'<media:(?:content|thumbnail)\b[^>]*?\burl="([^"]+)"'),
    re.compile(r'<enclosure\b(?=[^>]*\btype="image/)[^>]*?\burl="([^"]+)"'),
    re.compile(r'<img\b[^>]*?\bsrc="([^"]+)"'),
]
_NOT_IMAGE = re.compile(r"\.(mp3|mp4|m4a|mov|webm)(\?|$)", re.I)


def _image(block: str) -> str | None:
    """The item's picture: media:content or media:thumbnail, an image enclosure, else the first <img> in its HTML."""
    for where, pattern in ((block, _IMAGE[0]), (block, _IMAGE[1]), (html.unescape(block), _IMAGE[2])):
        for url in pattern.findall(where):
            url = html.unescape(url)
            if url.startswith("http") and not _NOT_IMAGE.search(url):
                return url
    return None


def parse(xml: str) -> list[dict]:
    """RSS items or Atom entries as {title, url, summary, at, image}; video and live pages are skipped."""
    out = []
    for block in re.findall(r"<(?:item|entry)[\s>].*?</(?:item|entry)>", xml, re.S):
        href = re.search(r'<link[^>]*?href="([^"]+)"', block)
        url = html.unescape(href.group(1) if href else _text(_field(block, "link")))
        title = _text(_field(block, "title"))
        if not (title and url.startswith("http")) or coverage.NOT_ARTICLE.search(url):
            continue
        out.append({"title": title, "url": url, "summary": _text(_field(block, "description", "summary"))[:300],
                    "at": _when(_field(block, "pubDate", "published", "updated")), "image": _image(block)})
    return out


def pull(get=coverage.http_get, now: float | None = None, max_age: int = MAX_AGE) -> list[dict]:
    """The newest items of every outlet that has a feed, newest first. A dead feed is skipped."""
    now = now or time.time()
    rows = [o for o in coverage.OUTLETS if o.get("feed")]

    def one(o: dict) -> list[dict]:
        try:
            items = parse(get(o["feed"]))
        except Exception:
            return []
        fresh = [i for i in items if i["at"] and now - i["at"] <= max_age]
        return [{**i, "outlet": o["name"], "lean": o["lean"]} for i in sorted(fresh, key=lambda i: -i["at"])[:PER_FEED]]

    with ThreadPoolExecutor(12) as pool:
        return sorted((i for items in pool.map(one, rows) for i in items), key=lambda i: -i["at"])


CLUSTER_SYSTEM = (
    "You group news headlines from many outlets into stories. A story is one event (one announcement, vote, "
    "ruling, incident or statement), not a topic. Return every story that at least two DIFFERENT outlets "
    "cover, with a short neutral title of at most 12 words, the numbers of its headlines, and its topic: one "
    "of Politics, World, Economy, Justice, Health, Science, Culture, Other. A headline "
    "belongs to at most one story. Leave out opinion columns, explainers and headlines that match nothing."
)
TOPICS = ("Politics", "World", "Economy", "Justice", "Health", "Science", "Culture", "Other")
CLUSTER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["stories"],
    "properties": {"stories": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["title", "items", "topic"],
        "properties": {"title": {"type": "string"}, "items": {"type": "array", "items": {"type": "integer"}}, "topic": {"type": "string"}}}}},
}


def cluster(items: list[dict], call=rewrite.cheap) -> list[dict]:
    """[{title, items: positions in `items`}] for stories two or more outlets cover, most outlets first."""
    lines = [f"[{n}] ({i['outlet']}) {i['title']}" for n, i in enumerate(items[:MAX_HEADLINES])]
    raw = call(CLUSTER_SYSTEM, [{"role": "user", "content": "\n".join(lines)}], CLUSTER_SCHEMA)
    stories = []
    for s in rewrite._json(raw).get("stories", []) if raw else []:
        ids = sorted({n for n in s.get("items", []) if 0 <= n < len(lines)})
        outlets = {items[n]["outlet"] for n in ids}
        if len(outlets) >= 2:
            stories.append({"title": s["title"], "items": ids, "outlets": len(outlets), "topic": s.get("topic") if s.get("topic") in TOPICS else "Other"})
    stories.sort(key=lambda s: -s["outlets"])  # stable: Claude's order breaks ties
    return [{"title": s["title"], "items": s["items"], "topic": s["topic"]} for s in stories]


def _mean(values: list) -> float | None:
    got = [v for v in values if v is not None]
    return round(sum(got) / len(got), 2) if got else None


def _margin(values: list) -> float | None:
    """Half-width of the 95% range of a mean (1.96 standard errors); None under three values."""
    got = [v for v in values if v is not None]
    if len(got) < 3:
        return None
    return round(1.96 * statistics.stdev(got) / len(got) ** 0.5, 2)


def position(leans: list[dict]) -> dict | None:
    """Mean lean of a set of articles on each axis, over the articles that had signal there; `tilt` is the
    two axes as one left-right number, `loaded` and `opinion` the mean shares of sentences the local model flags
    (server.wording). `margin` says how far each mean could be off: the half-width of its 95% range."""
    scored = [e for e in leans if e.get("economic") is not None or e.get("social") is not None]
    if not scored:
        return None
    series = {"economic": [e.get("economic") for e in scored], "social": [e.get("social") for e in scored],
              "tilt": [_mean([e.get("economic"), e.get("social")]) for e in scored],  # one left-right number per article
              "loaded": [e.get("loaded") for e in leans], "opinion": [e.get("opinion") for e in leans],
              "local": [e.get("local") for e in scored]}  # direction.read, over the same articles as `tilt` so the two compare
    return {**{k: _mean(v) for k, v in series.items()}, "margin": {k: _margin(v) for k, v in series.items()}, "n": len(leans), "scored": len(scored)}


KINDS = ("news", "opinion")


def positions(leans: dict[str, dict] | list[dict], kind: str | None = None) -> list[dict]:
    """One dot per outlet; outlets with no scored article are left out. `leans` is the saved scores by article
    address; with `kind` ("news" or "opinion", see coverage.kind) only that kind of article counts."""
    entries = [{"url": url, **e} for url, e in leans.items()] if isinstance(leans, dict) else leans
    by: dict[str, list[dict]] = {}
    for e in entries:
        if kind is None or coverage.kind(e.get("url", ""), e.get("title", ""), e.get("opinion")) == kind:
            by.setdefault(e["outlet"], []).append(e)
    return [{"outlet": name, **p} for name, es in by.items() if (p := position(es))]


def agreement(dots: list[dict], ratings: dict[str, str], near: float = 0.25, key: str = "tilt") -> dict:
    """How often the lean read from the text (outlet names hidden) lands on the side of the outlet's published
    rating: left of -`near` for a left rating, right of +`near` for a right one, between them for centre.
    Only outlets with three or more scored articles count. `key` "local" checks defacto's own model (direction.read) instead of Claude."""
    side = lambda t: "left" if t < -near else "right" if t > near else "centre"  # noqa: E731
    rated = [(side(d[key]), ratings[d["outlet"]]) for d in dots if d.get(key) is not None and d["scored"] >= 3 and ratings.get(d["outlet"])]
    return {"n": len(rated), "agree": sum(got == want for got, want in rated),
            "opposite": sum({got, want} == {"left", "right"} for got, want in rated)}


# ---- local store ----
def _load(name: str, default):
    try:
        return json.loads((data_dir() / name).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save(name: str, value) -> None:
    (data_dir() / name).write_text(json.dumps(value))


def settings() -> dict:
    return {"background": True, **_load("settings.json", {})}


def save_settings(value: dict) -> None:
    _save("settings.json", value)


def feed() -> dict:
    return _load("feed.json", {"at": None, "items": [], "stories": []})


def _bare(url: str) -> str:
    return url.split("#")[0].split("?")[0].rstrip("/")


def story_for(url: str) -> list[dict]:
    """Feed items from other outlets on the story this article belongs to, one per outlet; [] when it is in no story."""
    f = feed()
    for s in f["stories"]:
        members = [f["items"][n] for n in s["items"]]
        own = next((m for m in members if _bare(m["url"]) == _bare(url)), None)
        if own:
            seen = {own["outlet"]}
            return [m for m in members if not (m["outlet"] in seen or seen.add(m["outlet"]))]
    return []


def _firsts(members: list[dict]) -> list[dict]:
    """One article per outlet, the first of each: what a story's rewrite is built from."""
    seen: set[str] = set()
    return [m for m in members if not (m["outlet"] in seen or seen.add(m["outlet"]))][:coverage.MAX_ARTICLES]


def _links(members: list[dict], briefs: dict) -> list[str]:
    """The article links a story's rewrite is built from: one per outlet. A story that already has a rewrite
    keeps that rewrite's links while at least two, and at least half, of its articles are still in the story,
    so outlets joining later do not make Claude write the whole story (and its four slanted versions) again."""
    have = {m["url"] for m in members}
    best, most = None, 0
    for key in briefs:
        urls = key.split("\n")
        shared = len(have.intersection(urls))
        if shared > most and shared >= max(2, (len(urls) + 1) // 2):
            best, most = urls, shared
    return best or [m["url"] for m in _firsts(members)]


def story_urls(url: str) -> list[str]:
    """The links the feed's story holding this article is rewritten from; [] when it is in no story.
    A pasted link then opens the same saved rewrite as the story's card."""
    f = feed()
    for s in f["stories"]:
        members = [f["items"][n] for n in s["items"]]
        if any(_bare(m["url"]) == _bare(url) for m in members):
            return _links(members, _load("briefs.json", {}))
    return []


def brief_key(urls: list[str]) -> str:
    return "\n".join(sorted(urls))


def card(story: dict, members: list[dict], briefs: dict) -> dict:
    """A story as the feed shows it: one link per outlet (what its rewrite is built from), how many
    left, centre and right outlets cover it, and, once its rewrite is saved, the neutral headline,
    the opening sentence and the claim only one outlet reported that matters most (failing that, the first only one side's outlets reported)."""
    out = {
        "title": story["title"], "topic": story.get("topic", "Other"), "articles": members, "urls": _links(members, briefs),
        "image": next((m["image"] for m in members if m.get("image")), None), "image_by": next((m["outlet"] for m in members if m.get("image")), None),
        "at": max(m["at"] or 0 for m in members),
        "split": {side: len({m["outlet"] for m in members if m["lean"] == side}) for side in coverage.LEANS}, "ready": False,
    }
    b = briefs.get(brief_key(out["urls"]))
    if b and b.get("sentences"):
        body = [s for s in b["sentences"] if s.get("body", True)]
        # The single-outlet fact Claude picked as the one most worth knowing (coverage.standout), else the first.
        ids = coverage.alone(b)
        alone = b["sentences"][b["standout"] if b.get("standout") in ids else ids[0]] if ids else None
        # No outlet stands alone: then a fact only one side's outlets reported, when the other side covers the story too.
        sides = {a.get("lean") for a in b["articles"]}
        one_side = None if alone else next(((s, side) for s in b["sentences"] for side in ("left", "right")
                                            if {b["articles"][n].get("lean") for n in s["sources"]} == {side} and {"left", "right"} <= sides), None)
        out |= {"title": b["headline"] or out["title"], "ready": True, "dek": body[0]["text"] if body else "",
                "hook": {"text": alone["text"], "by": b["articles"][alone["sources"][0]]["outlet"]} if alone
                else {"text": one_side[0]["text"], "by": f"{one_side[1]}-rated outlets"} if one_side else None,
                "words": sum(len(s["text"].split()) for s in body)}
    return out


def served() -> list[dict]:
    return _load("served.json", [])


def served_summary(shown: list[dict]) -> list[dict]:
    """What each feed (Google News, X, ...) put in front of the reader, by the outlets' ratings; busiest feed first."""
    by: dict[str, list[dict]] = {}
    for e in shown:
        by.setdefault(e["surface"], []).append(e)
    out = []
    for surface, es in sorted(by.items(), key=lambda kv: -len(kv[1])):
        count: dict[str, int] = {}
        for e in es:
            count[e["outlet"]] = count.get(e["outlet"], 0) + 1
        out.append({"surface": surface, "n": len(es), "split": {side: sum(e["lean"] == side for e in es) for side in coverage.LEANS},
                    "outlets": [[k, v] for k, v in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:8]]})
    return out


def leans() -> dict[str, dict]:
    return _load("leans.json", {})


def refresh() -> dict:
    items = pull()
    out = {"at": int(time.time()), "items": items, "stories": cluster(items) if items else []}
    _save("feed.json", out)
    _save("company.json", {**_load("company.json", {}), **company(out)})  # kept across pulls: one feed has few stories per outlet
    return out


COMPANY_MIN = 4  # stories an outlet needs before its story choice is shown


def company(f: dict) -> dict[str, dict]:
    """For each article in a story of the feed: which side's outlets cover that story with it. `score` is
    (right-rated - left-rated) / (right-rated + left-rated) among the other outlets on the story, from -1 (only
    the left covers it) to +1; articles on stories with fewer than two such outlets are left out.
    It reads no text: only who published on what."""
    out = {}
    for s in f["stories"]:
        by = {m["outlet"]: m for m in (f["items"][n] for n in s["items"])}
        for name, m in by.items():
            sides = [o["lean"] for other, o in by.items() if other != name]
            left, right = sides.count("left"), sides.count("right")
            if left + right >= 2:
                out[m["url"]] = {"outlet": name, "score": round((right - left) / (right + left), 2)}
    return out


def story_choice(rows: dict[str, dict] | None = None) -> dict[str, float]:
    """Each outlet's mean company score against the mean of all articles: below 0, it covers what the left
    covers more than the average outlet does; above 0, what the right covers. Outlets under COMPANY_MIN stories are left out."""
    rows = _load("company.json", {}) if rows is None else rows
    if not rows:
        return {}
    base = sum(r["score"] for r in rows.values()) / len(rows)
    by: dict[str, list[float]] = {}
    for r in rows.values():
        by.setdefault(r["outlet"], []).append(r["score"])
    return {name: round(sum(v) / len(v) - base, 2) for name, v in by.items() if len(v) >= COMPANY_MIN}


def score_outlets(per_outlet: int, items: list[dict], wording=None) -> dict[str, dict]:
    """Lean of each outlet's newest `per_outlet` readable articles, added to the cache. `wording` (article
    text -> {loaded, opinion}, see server.wording) adds the local model's two shares."""
    cache = leans()
    todo, count = [], {}
    for i in items:
        if count.get(i["outlet"], 0) < per_outlet:
            count[i["outlet"]] = count.get(i["outlet"], 0) + 1
            if i["url"] not in cache:
                todo.append(i)

    def one(i: dict):
        try:
            art = coverage.fetch_article(i["url"])
            est = art and lean.estimate(art["title"] or i["title"], art["text"])
        except Exception as e:
            print(i["outlet"], "failed:", e)
            return None
        return est and (i["url"], {"outlet": i["outlet"], "title": i["title"], **{k: est[k] for k in ("economic", "social", "label")}}, art["text"])

    with ThreadPoolExecutor(8) as pool:
        for got in pool.map(one, todo):
            if got:
                cache[got[0]] = {**got[1], **(wording(got[2]) if wording else {"loaded": None, "opinion": None})}  # the model runs here, on one thread
    _save("leans.json", cache)
    return cache


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-outlet", type=int, default=8)
    args = ap.parse_args()
    from factsfirst import direction
    from factsfirst.engines import LocalEngine
    from factsfirst.server import _ensure_punkt, wording

    _ensure_punkt()
    engine = LocalEngine.from_env()
    f = refresh()
    print(len(f["items"]), "items,", len(f["stories"]), "stories")
    scored = score_outlets(args.per_outlet, f["items"], lambda text: wording(text, engine.classify) | direction.read(text))
    for p in sorted(positions(scored), key=lambda p: p["tilt"] or 0):
        print(f"{p['outlet']:30} econ {p['economic']}  social {p['social']}  loaded {p['loaded']}  opinion {p['opinion']}  ({p['scored']}/{p['n']} scored)")
