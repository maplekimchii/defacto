"""One Claude call per article: neutral headline, factual claims with source sentence ids,
and a neutral replacement for each loaded word."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from factsfirst.engines import Labels
from factsfirst.highlight import LoadedWord

MODEL = "claude-opus-5-5"

SYSTEM = (
    "You help readers see a news article's facts before its framing. You receive the article's "
    "headline and its numbered sentences, each labelled by a classifier as factual, somewhat or "
    "opinionated, plus words a bias model marked as loaded.\n"
    "Return:\n"
    "- headline: the headline rewritten in neutral, plain wording, same facts, no adjectives of judgment.\n"
    "- claims: 3 to 8 short factual claims the article makes, in plain words, most important first. "
    "Each lists the ids of the sentences it comes from. Only claims stated in the article; do not add "
    "outside knowledge and do not judge whether they are true. Skip opinions, predictions and quotes "
    "of opinion.\n"
    "- neutral: for every loaded word given, one neutral replacement that fits the sentence "
    "grammatically (same tense and number). Use the exact word as given."
)

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["headline", "claims", "neutral"],
    "properties": {
        "headline": {"type": "string"},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["text", "source_ids"],
                "properties": {
                    "text": {"type": "string"},
                    "source_ids": {"type": "array", "items": {"type": "integer"}},
                },
            },
        },
        "neutral": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["sentence_id", "word", "replacement"],
                "properties": {
                    "sentence_id": {"type": "integer"},
                    "word": {"type": "string"},
                    "replacement": {"type": "string"},
                },
            },
        },
    },
}


@dataclass
class Rewrite:
    headline: str
    claims: list[dict] = field(default_factory=list)
    neutral: dict[int, dict[str, str]] = field(default_factory=dict)


def build_messages(title: str, sentences: list[str], labels: list[Labels], loaded: dict[int, list[LoadedWord]]) -> list[dict]:
    lines = [f"Headline: {title}", "", "Sentences:"]
    for i, s in enumerate(sentences):
        tag = labels[i].opinion if i < len(labels) else "unknown"
        lines.append(f"[{i}] ({tag}) {s}")
    words = [f"[{i}] {w.word}" for i, ws in sorted(loaded.items()) for w in ws]
    lines += ["", "Loaded words:", *(words or ["(none)"])]
    return [{"role": "user", "content": "\n".join(lines)}]


def parse_rewrite(raw: str, n_sentences: int) -> Rewrite:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    obj = json.loads(text)
    claims = [
        {"text": c["text"], "source_ids": [i for i in c.get("source_ids", []) if 0 <= i < n_sentences]}
        for c in obj.get("claims", [])
    ]
    neutral: dict[int, dict[str, str]] = {}
    for n in obj.get("neutral", []):
        if 0 <= n["sentence_id"] < n_sentences:
            neutral.setdefault(n["sentence_id"], {})[n["word"]] = n["replacement"]
    return Rewrite(
        headline=obj.get("headline", ""),
        claims=[c for c in claims if c["source_ids"]],
        neutral=neutral,
    )


def has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def rewrite(title: str, sentences: list[str], labels: list[Labels], loaded: dict[int, list[LoadedWord]]) -> Rewrite | None:
    """None when no key is set or Claude declines; the panel then shows labels only."""
    if not has_key():
        return None
    import anthropic

    client = anthropic.Anthropic(timeout=30, max_retries=1)
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        messages=build_messages(title, sentences, labels, loaded),
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if resp.stop_reason == "refusal":
        return None
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return parse_rewrite(text, len(sentences))
