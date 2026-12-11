"""The lead photo is a choice too. Claude describes how the photo shows its subject and
whether that is flattering, unflattering or neutral. defacto never edits or replaces a photo."""

from __future__ import annotations

import base64
import urllib.request

from factsfirst import rewrite
from factsfirst.coverage import UA

MAX_BYTES = 4_500_000
TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}

SYSTEM = (
    "You look at the lead photo of a news article, with its caption and the article's headline. Editors choose "
    "one frame out of many, and that choice can flatter or diminish the person shown.\n"
    "- shows_person: whether the photo's main subject is a person or people.\n"
    "- depiction: one plain sentence on how the subject is shown: expression, camera angle, crop, lighting, setting.\n"
    "- tag: flattering, unflattering or neutral, judged only from how the subject is shown, not from who they are.\n"
    "- reason: one plain sentence on what in the frame makes it so.\n"
    "- sure: false when the image is unclear, is a graphic or chart, or you cannot judge.\n"
    "Do not identify anyone from their face; refer to people as the caption does, or as 'the subject'."
)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["shows_person", "sure", "tag", "depiction", "reason"],
    "properties": {
        "shows_person": {"type": "boolean"},
        "sure": {"type": "boolean"},
        "tag": {"type": "string", "enum": ["flattering", "unflattering", "neutral"]},
        "depiction": {"type": "string"},
        "reason": {"type": "string"},
    },
}


def fetch_image(url: str) -> tuple[bytes, str]:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        return r.read(MAX_BYTES + 1), (r.headers.get("content-type") or "").split(";")[0].strip().lower()


def describe(image_url: str, caption: str, alt: str, title: str, call=rewrite._call, get=fetch_image) -> dict | None:
    """{tag, depiction, reason}; None when there is no person, Claude is unsure, or the image cannot be used."""
    data, media_type = get(image_url)
    if media_type not in TYPES or len(data) > MAX_BYTES:
        return None
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": base64.b64encode(data).decode()}},
        {"type": "text", "text": f"Headline: {title}\nCaption: {caption or '(none)'}\nAlt text: {alt or '(none)'}"},
    ]
    raw = call(SYSTEM, [{"role": "user", "content": content}], SCHEMA)
    obj = rewrite._json(raw) if raw else {}
    if not (obj.get("shows_person") and obj.get("sure")):
        return None
    return {k: obj[k] for k in ("tag", "depiction", "reason")}
