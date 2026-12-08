"""Other coverage: the same story at other outlets, and which claims each one reports.

Selection and omission cannot be seen in one article, only by comparison. This finds one
readable article per lean (left, centre, right) through Bing News search, then one Claude
call checks they cover the same event and sorts the claims into: shared, only in this
article, not in this article. The outlet table only picks and labels the comparison; it
says nothing about any single article.
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from factsfirst import rewrite

OUTLETS = json.loads((Path(__file__).parent / "outlets.json").read_text())["outlets"]
LEANS = ("left", "centre", "right")
UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}
NOT_ARTICLE = re.compile(r"/(video|videos|live|watch|live-news|gallery|podcast)s?/", re.I)
MIN_CHARS = 800  # shorter than this is a paywall stub, a video page or a teaser
MAX_CHARS = 7000  # per article sent to Claude
TRIES = 4  # candidates fetched per lean before giving up
SEARCH_TRIES = 3


def _row(url: str) -> dict | None:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return next((o for o in OUTLETS if host == o["domain"] or host.endswith("." + o["domain"])), None)


def lean(url: str) -> str | None:
    row = _row(url)
    return row["lean"] if row else None


def outlet(url: str) -> str:
    row = _row(url)
    return row["name"] if row else (urllib.parse.urlparse(url).hostname or url).removeprefix("www.")


def http_get(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        return r.read(3_000_000).decode("utf-8", "replace")


def parse_rss(xml: str) -> list[dict]:
    """Bing News RSS items as {title, url}; Bing wraps the real link in a `url` parameter."""
    out = []
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
        title, link = re.search(r"<title>(.*?)</title>", item, re.S), re.search(r"<link>(.*?)</link>", item, re.S)
        if not (title and link):
            continue
        url = html.unescape(link.group(1).strip())
        url = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("url", [url])[0]
        if not NOT_ARTICLE.search(url):
            out.append({"title": html.unescape(title.group(1).strip()), "url": url})
    return out


def fetch_article(url: str) -> dict | None:
    """{title, text, url, image}, or None when the page cannot be read as an article."""
    import trafilatura

    try:
        doc = json.loads(trafilatura.extract(http_get(url), output_format="json", with_metadata=True, include_comments=False) or "{}")
    except Exception:
        return None
    text = (doc.get("text") or "").strip()
    if len(text) < MIN_CHARS:
        return None
    return {"title": doc.get("title") or "", "text": text, "url": url, "image": doc.get("image") or None}


def labelled(article: dict) -> dict:
    return {**article, "outlet": outlet(article["url"]), "lean": lean(article["url"])}


def gather(query: str, own_url: str, get=http_get, fetch=fetch_article, pause: float = 0.7) -> list[dict]:
    """At most one readable article per lean, never from the reader's own outlet."""
    own = _row(own_url)
    found, seen = [], set()
    for side in LEANS:
        sites = [o["domain"] for o in OUTLETS if o["lean"] == side and o["search"] and o is not own]
        # All of the lean's outlets in one search first, then its first two outlets one by one.
        queries = [f"{query} ({' OR '.join('site:' + s for s in sites)})", *(f"{query} site:{s}" for s in sites[:2])]
        article, tried = None, 0
        for q in queries:
            for c in _search(q, get, pause):
                if c["url"] in seen or _row(c["url"]) is own or lean(c["url"]) != side:
                    continue
                seen.add(c["url"])
                tried += 1
                article = fetch(c["url"])
                if article or tried >= TRIES:
                    break
            if article or tried >= TRIES:
                break
        if article:
            found.append(labelled(article))
    return found


def _search(q: str, get, pause: float) -> list[dict]:
    for attempt in range(SEARCH_TRIES):  # Bing's RSS often answers with an empty feed, then works
        try:
            found = parse_rss(get("https://www.bing.com/news/search?" + urllib.parse.urlencode({"q": q, "format": "rss"})))
        except Exception:
            found = []
        if found:
            return found
        time.sleep(pause * (attempt + 1))
    return []


SYSTEM = (
    "You compare news articles about what should be the same event. Article 0 is the one the reader has "
    "open; the others come from other outlets.\n"
    "1. same_event: for each other article, whether it reports the same event as article 0 (the same "
    "announcement, vote, incident or ruling, not merely the same topic or person).\n"
    "2. claims: the factual claims these articles make about the event, in short plain neutral sentences, "
    "each with the numbers of every article that states it. Use only the articles marked as the same event, "
    "plus article 0. Merge claims that say the same thing in different words. Include only checkable facts "
    "(who, what, when, where, numbers, what someone said or did); leave out opinions, predictions, "
    "background everyone knows, and style. Be careful before listing a claim as missing from an article: "
    "read it again, and count a claim as stated if the article says it in any wording. "
    "At most 8 claims per article, the most important for understanding the event first. "
    "Do not judge which article is right."
)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["same_event", "claims"],
    "properties": {
        "same_event": {
            "type": "array",
            "items": {"type": "object", "additionalProperties": False, "required": ["article", "same"],
                      "properties": {"article": {"type": "integer"}, "same": {"type": "boolean"}}},
        },
        "claims": {
            "type": "array",
            "items": {"type": "object", "additionalProperties": False, "required": ["text", "articles"],
                      "properties": {"text": {"type": "string"}, "articles": {"type": "array", "items": {"type": "integer"}}}},
        },
    },
}


def compare(this: dict, others: list[dict], call=rewrite._call) -> dict:
    """{articles, shared, only_here, not_here}; `articles` is empty when none covers the same event."""
    parts = [f"ARTICLE {i} ({'the open article' if i == 0 else a['outlet']})\nHeadline: {a['title']}\n{a['text'][:MAX_CHARS]}"
             for i, a in enumerate([this, *others])]
    raw = call(SYSTEM, [{"role": "user", "content": "\n\n---\n\n".join(parts)}], SCHEMA)
    obj = rewrite._json(raw) if raw else {}
    same = {e["article"] for e in obj.get("same_event", []) if e.get("same") and 1 <= e.get("article", 0) <= len(others)}
    kept = [others[i - 1] for i in sorted(same)]
    out = {"articles": [{k: a.get(k) for k in ("outlet", "lean", "url", "title", "image")} for a in kept], "shared": [], "only_here": [], "not_here": []}
    if not kept:
        return out
    for c in obj.get("claims", []):
        cited = set(c.get("articles", []))
        elsewhere = sorted(cited & same)
        if 0 in cited and elsewhere:
            out["shared"].append(c["text"])
        elif 0 in cited and cited == {0}:
            out["only_here"].append(c["text"])
        elif elsewhere and 0 not in cited:
            out["not_here"].append({"text": c["text"], "sources": [{k: others[i - 1].get(k) for k in ("outlet", "lean", "url")} for i in elsewhere]})
    return out
