"""The reader's history: one entry per article they analyzed, with its lean estimate.
A JSON file on the reader's own machine (DEFACTO_DATA, default ~/.defacto); it is never sent anywhere."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from factsfirst.coverage import outlet


def data_dir() -> Path:
    d = Path(os.environ.get("DEFACTO_DATA") or Path.home() / ".defacto")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _file() -> Path:
    return data_dir() / "history.json"


def entries() -> list[dict]:
    try:
        return json.loads(_file().read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


FIELDS = ("title", "economic", "social", "label", "loaded", "opinion", "local", "local_label", "at_lean", "yours", "defacto")  # lean estimate, loaded-wording and opinion shares, our own model's lean (direction.read); the reader's 1-5 rating and defacto's


def record(entry: dict) -> None:
    """One entry per URL (fragment ignored). New fields are merged in, so the lean estimate and
    the reader's rating can arrive in either order."""
    url = entry["url"].split("#")[0]
    old = next((e for e in entries() if e["url"] == url), {})
    new = {**{k: None for k in FIELDS}, **old, **{k: entry[k] for k in FIELDS if k in entry},
           "url": url, "outlet": outlet(url), "at": int(time.time())}
    # ponytail: whole-file rewrite, no lock; fine for one reader, SQLite if writes ever overlap
    _file().write_text(json.dumps([*(e for e in entries() if e["url"] != url), new], indent=1))


def clear() -> None:
    _file().unlink(missing_ok=True)
