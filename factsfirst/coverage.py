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
MAX_ARTICLES = 12  # outlets read for one story's rewrite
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


PROMO = re.compile(r"click here|sign up|subscribe|newsletter|see more of our coverage|download the .{0,30}app|follow us on|^read more:|^related:|^watch:|^listen:|all rights reserved", re.I)


def clean(text: str) -> str:
    """The article without the outlet's own promotion: lines in capitals (links to other stories) and short
    lines that ask the reader to sign up, subscribe or get the app. They are not the writer's reporting, so they
    are neither shown nor scored."""
    keep = []
    for line in text.split("\n"):
        t = line.strip()
        letters = [c for c in t if c.isalpha()]
        shouting = len(t.split()) >= 3 and sum(c.isupper() for c in letters) > 0.8 * len(letters)
        if not (t and (shouting or (len(t) < 200 and PROMO.search(t)))):
            keep.append(line)
    return "\n".join(keep).strip()


OPINION_PATH = re.compile(r"/(opinions?|commentary|editorials?|columns?|columnists?|op-?eds?|voices|ideas|perspectives?)(/|$)", re.I)
OPINION_TITLE = re.compile(r"^\s*(opinion|editorial|commentary|column)\s*[:|]", re.I)
MOSTLY_OPINION = 0.5


def kind(url: str, title: str = "", opinion: float | None = None) -> str:
    """"opinion" for a piece its outlet files under opinion (by its address or title), or one where the local
    model finds at least half of the writer's sentences are not plain fact; else "news"."""
    filed = OPINION_PATH.search(urllib.parse.urlparse(url).path) or OPINION_TITLE.search(title or "")
    return "opinion" if filed or (opinion or 0) >= MOSTLY_OPINION else "news"


def fetch_article(url: str) -> dict | None:
    """{title, text, url, image}, or None when the page cannot be read as an article."""
    import trafilatura

    try:
        doc = json.loads(trafilatura.extract(http_get(url), output_format="json", with_metadata=True, include_comments=False) or "{}")
    except Exception:
        return None
    text = clean(doc.get("text") or "")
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


BRIEF_SYSTEM = (
    "You write one neutral news brief from several outlets' articles about what should be the same event.\n"
    "- same_event: the numbers of the articles that report the same event as the majority (the same "
    "announcement, vote, incident or ruling, not merely the same topic). Use only these.\n"
    "- headline: a plain, neutral headline for the event.\n"
    "- sentences: the article itself, rewritten in full so the reader needs no other: 12 to 24 sentences in 4 to 7 short paragraphs, "
    "the most important facts in the first paragraph, then detail, reaction and what happens next. Set "
    "new_paragraph to true on the first sentence of every paragraph after the first. Each sentence states "
    "checkable facts (who, what, when, where, numbers, what someone said or did) in plain neutral words: no "
    "loaded adjectives, no judgment, quotes attributed to their speaker. For each sentence list the numbers of "
    "EVERY article that states those facts, in any wording; read each article again before leaving it off. "
    "Build the brief on what the outlets agree on: facts that two or more articles state come first and carry "
    "the story. Read every sentence of every article before you write, so no supported fact is missed. "
    "Include a fact only one article reports when it matters for understanding the event, place it after the "
    "supported facts of its paragraph, and name that outlet inside the sentence, exactly as it is named in "
    "the ARTICLE line ('Fox News reported that ...'), so the reader knows it rests on one outlet. Never add a "
    "fact that is in none of the articles, and do not judge which article is right."
)
BRIEF_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["headline", "same_event", "sentences"],
    "properties": {
        "headline": {"type": "string"},
        "same_event": {"type": "array", "items": {"type": "integer"}},
        "sentences": {
            "type": "array",
            "items": {"type": "object", "additionalProperties": False, "required": ["text", "articles", "new_paragraph"],
                      "properties": {"text": {"type": "string"}, "articles": {"type": "array", "items": {"type": "integer"}}, "new_paragraph": {"type": "boolean"}}},
        },
    },
}


def brief(articles: list[dict], call=rewrite._call) -> dict | None:
    """One neutral brief from several articles: {headline, articles, sentences: [{text, sources, para, body}]},
    where `sources` are positions in the returned `articles` and `para` numbers the paragraph. `body` is
    False for a claim only one outlet reports that does not name that outlet in its own words: it is
    listed beside the article, not written into it. None when Claude declines."""
    parts = [f"ARTICLE {i} ({a['outlet']})\nHeadline: {a['title']}\n{a['text'][:MAX_CHARS]}" for i, a in enumerate(articles)]
    for _ in range(2):  # several outlets and under five sentences is a stub: ask once more
        raw = call(BRIEF_SYSTEM, [{"role": "user", "content": "\n\n---\n\n".join(parts)}], BRIEF_SCHEMA)
        if not raw:
            return None
        obj = rewrite._json(raw)
        if len(articles) < 2 or len(obj.get("sentences", [])) >= 5:
            break
    same = sorted({i for i in obj.get("same_event", []) if 0 <= i < len(articles)})
    at = {i: n for n, i in enumerate(same)}
    sentences, para = [], 0
    for n, s in enumerate(obj.get("sentences", [])):
        para += bool(n and s.get("new_paragraph"))
        sentences.append({"text": s["text"], "sources": sorted(at[i] for i in set(s.get("articles", [])) if i in at), "para": para})
    for s in sentences:
        only = articles[same[s["sources"][0]]]["outlet"] if len(s["sources"]) == 1 and len(same) > 1 else None
        s["body"] = not only or only.lower().removeprefix("the ") in s["text"].lower()
    return {
        "headline": obj.get("headline", ""),
        "articles": [{k: articles[i].get(k) for k in ("outlet", "lean", "url", "title", "image")} for i in same],
        "sentences": [s for s in sentences if s["sources"]],
    }


# The same brief as outlets of four leans would word it: the reader moves a slider and watches the framing change.
SLANTS = {
    "-2": "a strongly left-leaning outlet. The slant is plain to any reader: charged word choice, the left's framing of who is responsible, the facts the left cares about first. It leaves out several facts that do not help its case, and adds context freely",
    "-1": "a slightly left-leaning outlet. The slant is subtle: a few word choices, the order of emphasis, whose view frames the story. It leaves out one or two facts at most, and adds one piece of context at most",
    "1": "a slightly right-leaning outlet. The slant is subtle: a few word choices, the order of emphasis, whose view frames the story. It leaves out one or two facts at most, and adds one piece of context at most",
    "2": "a strongly right-leaning outlet. The slant is plain to any reader: charged word choice, the right's framing of who is responsible, the facts the right cares about first. It leaves out several facts that do not help its case, and adds context freely",
}
SLANT_SYSTEM = (
    "You show a reader how one event reads in outlets on different sides. You receive a neutral news brief with "
    "its sentences numbered. Write the story as it would run in {who}.\n"
    "An outlet slants a story in three ways, and you do each as that outlet would:\n"
    "- Reword: word choice, verbs of attribution (said versus claimed or admitted), labels for people and groups, "
    "which fact leads a paragraph, whose view is given as the frame.\n"
    "- Leave out: drop facts that outlet would play down or skip.\n"
    "- Add: background that outlet would bring in to make its case, such as a person's record, an earlier event "
    "or a comparison. Add only what is true as far as you know and what a real outlet could print: no invented "
    "quotation, number or source.\n"
    "Quotations you keep stay word for word. It stays a news article, not an opinion column: no first person. Do "
    "not print the sentence numbers.\n"
    "Return the headline and the paragraphs, then three lists that let the reader see what you did. `loaded`: up "
    "to 14 short phrases (one to five words) that carry the slant by wording. `added`: every passage you added, "
    "each the shortest run of words that holds the added claim. Copy the entries of both lists character for "
    "character from your paragraphs. `left_out`: the numbers of the brief's sentences none of whose facts are in "
    "your text."
)
SLANT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["headline", "paragraphs", "loaded", "added", "left_out"],
    "properties": {"headline": {"type": "string"}, "paragraphs": {"type": "array", "items": {"type": "string"}},
                   "loaded": {"type": "array", "items": {"type": "string"}}, "added": {"type": "array", "items": {"type": "string"}},
                   "left_out": {"type": "array", "items": {"type": "integer"}}},
}


def slanted(brief: dict | None) -> bool:
    """True when the brief has its slanted versions in the current shape (with what each added and left out)."""
    slants = (brief or {}).get("slants") or {}
    return bool(slants) and all("added" in v for v in slants.values())


def slant(brief: dict, side: str, call=rewrite._call) -> dict | None:
    """{headline, paragraphs, loaded, added, left_out} for one key of SLANTS; None when Claude declines or
    returns no text. `loaded` and `added` keep only passages that really are in the returned paragraphs;
    `left_out` is the text of the brief's sentences the version dropped."""
    body = [s["text"] for s in brief["sentences"] if s.get("body", True)]
    paras: dict[int, list[str]] = {}
    for n, s in enumerate((s for s in brief["sentences"] if s.get("body", True)), 1):
        paras.setdefault(s.get("para", 0), []).append(f"[{n}] {s['text']}")
    numbered = "\n\n".join(" ".join(p) for _, p in sorted(paras.items()))
    raw = call(SLANT_SYSTEM.format(who=SLANTS[side]), [{"role": "user", "content": f"Headline: {brief['headline']}\n\n{numbered}"}], SLANT_SCHEMA)
    obj = rewrite._json(raw) if raw else {}
    paragraphs = [p.strip() for p in obj.get("paragraphs", []) if p.strip()]
    if not paragraphs:
        return None
    present = lambda key: [w for w in dict.fromkeys(w.strip() for w in obj.get(key, [])) if w and any(w in p for p in paragraphs)]  # noqa: E731
    return {"headline": obj.get("headline") or brief["headline"], "paragraphs": paragraphs, "loaded": present("loaded"), "added": present("added"),
            "left_out": [body[n - 1] for n in dict.fromkeys(obj.get("left_out", [])) if isinstance(n, int) and 0 < n <= len(body)]}


STANDOUT_SYSTEM = (
    "You receive a news story's headline and numbered facts that only one outlet reported. Pick the one a reader "
    "of the other outlets would most regret missing: the fact that most changes how the story reads. A routine "
    "detail (a next step everyone expects, a date, a title) is a poor pick when a fact of substance is there. "
    "Return its number."
)
STANDOUT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["pick"], "properties": {"pick": {"type": "integer"}}}


def alone(brief: dict) -> list[int]:
    """Indexes of the brief's sentences that one outlet alone reported; none when the brief rests on one article."""
    return [n for n, s in enumerate(brief["sentences"]) if len(s["sources"]) == 1] if len(brief["articles"]) > 1 else []


def standout(brief: dict, call=rewrite._call) -> int | None:
    """Index, in the brief's sentences, of the single-outlet fact a reader would most regret missing.
    The only one when there is one; None when there is none or Claude gives no usable answer."""
    ids = alone(brief)
    if len(ids) < 2:
        return ids[0] if ids else None
    lines = "\n".join(f"[{k}] {brief['sentences'][n]['text']}" for k, n in enumerate(ids, 1))
    raw = call(STANDOUT_SYSTEM, [{"role": "user", "content": f"Headline: {brief['headline']}\n\n{lines}"}], STANDOUT_SCHEMA)
    pick = (rewrite._json(raw) if raw else {}).get("pick")
    return ids[pick - 1] if isinstance(pick, int) and 0 < pick <= len(ids) else None
