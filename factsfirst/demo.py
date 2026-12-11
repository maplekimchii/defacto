"""Demo data: a made-up reader, so the chart and "Your feeds" have something to show.

    uv run python -m factsfirst.demo          # add the mock reader
    uv run python -m factsfirst.demo --undo   # take every mock entry out again

The reader is invented; the articles are real. Each "read" article is one whose lean defacto has
already estimated (the outlet cache), and each "shown" headline is a real one from today's feeds.
Every entry added carries "mock": true, and the real entries are left alone.
"""

from __future__ import annotations

import argparse
import json
import random
import time

from factsfirst import feeds, history

READ = {"left": 17, "centre": 5, "right": 6}  # articles the mock reader opened, by outlet rating
SHOWN = {  # headlines each feed "showed", by outlet rating
    "news.google.com": {"left": 30, "centre": 11, "right": 7},
    "x.com": {"left": 9, "centre": 4, "right": 23},
    "reddit.com": {"left": 17, "centre": 5, "right": 2},
}


def undo() -> None:
    history._file().write_text(json.dumps([e for e in history.entries() if not e.get("mock")], indent=1))
    feeds._save("served.json", [e for e in feeds.served() if not e.get("mock")])


def seed(seed: int = 7) -> tuple[int, int]:
    undo()
    rnd, now = random.Random(seed), int(time.time())
    table = {o["name"]: o["lean"] for o in feeds.coverage.OUTLETS}
    scored = [(url, e) for url, e in feeds.leans().items() if e.get("label")]
    read = []
    for side, n in READ.items():
        pool = [(u, e) for u, e in scored if table.get(e["outlet"]) == side]
        for url, e in rnd.sample(pool, min(n, len(pool))):
            at = now - rnd.randint(600, 5 * 86400)
            entry = {"title": e["title"], "economic": e["economic"], "social": e["social"], "label": e["label"], "at_lean": at,
                     "yours": None, "defacto": None, "url": url, "outlet": e["outlet"], "at": at, "mock": True}
            # The mock reader goes easy on articles that lean left and hard on ones that lean right.
            if e["label"] in ("left", "right") and rnd.random() < 0.6:
                entry["defacto"] = rnd.randint(2, 4)
                entry["yours"] = max(1, min(5, entry["defacto"] + (-rnd.randint(1, 2) if e["label"] == "left" else rnd.randint(0, 1))))
            read.append(entry)
    history._file().write_text(json.dumps([*history.entries(), *sorted(read, key=lambda e: e["at"])], indent=1))

    items, shown = feeds.feed()["items"], []
    for surface, mix in SHOWN.items():
        for side, n in mix.items():
            pool = [i for i in items if i["lean"] == side]
            shown += [{"surface": surface, "outlet": i["outlet"], "lean": side, "title": i["title"], "at": now - rnd.randint(60, 86400), "mock": True}
                      for i in rnd.sample(pool, min(n, len(pool)))]
    feeds._save("served.json", [*feeds.served(), *shown])
    return len(read), len(shown)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--undo", action="store_true")
    if ap.parse_args().undo:
        undo()
        print("mock entries removed")
    else:
        print("added %d read articles and %d shown headlines (mock)" % seed())
