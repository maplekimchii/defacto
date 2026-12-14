"""One Claude call per article: neutral headline, factual claims with source sentence ids,
and a neutral replacement for each loaded word."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from factsfirst.biases import BIAS_TYPES, describe
from factsfirst.engines import Labels
from factsfirst.highlight import LoadedWord

MODEL = "claude-opus-5-5"  # writing: the story rewrite, its slanted versions, neutral rewording
CHEAP = "claude-haiku-5-5"  # sorting: grouping headlines into stories, picking a fact. About 40 times cheaper per token.
# Lean estimates stay on MODEL: on 22 articles the cheap model put 3 on the opposite side from MODEL and agreed on the label for 13.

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
    "grammatically (same tense and number). Use the exact word as given. The replacement must mean the "
    "same thing minus the judgment: return an empty string when the word is a loaded modifier best deleted, "
    "and the word itself when it is already neutral. Never substitute a different description.\n"
    "- bias: each sentence that shows one of these bias types, judged on its own wording "
    "(not on the classifier labels). Give the type and the exact words from the sentence that "
    "show it (the shortest span that carries the bias, copied character for character). For each also give: "
    "why, at most 12 plain words on what makes it biased; "
    "neutral, a rewording of exactly those words that fits the sentence in their place and keeps every fact "
    "(read the sentence with your replacement in it: it must still be a complete, grammatical sentence) "
    "(an empty string when the fix is to delete a loaded modifier such as 'radical' or 'so-called'; null when "
    "no rewording is possible without changing the facts, when the words are inside a quotation, or when "
    "the type is identity_detail or unsupported_claim; never a different description of your own, and never the same words); "
    "attributed_to, only when the words are a charged description of something that happened "
    "(e.g. 'aggressively shoved'): the source the article gives for that description, or 'the writer' "
    "when the article gives none; null otherwise. "
    "A sentence can have more than one type. Leave neutral sentences out; most news "
    "sentences are neutral, so an empty list is normal. Quoting someone's opinion with "
    "attribution is not bias by the writer, but the verb that frames it can be (slammed, admitted, "
    "ranted versus said).\n" + describe() + "\n"
    "- sourcing: whether the people quoted or cited come overwhelmingly from one side of the story. "
    "one_sided is true only when the article quotes several people from one side and none or almost "
    "none from the other; summary is one plain sentence, e.g. 'Quotes three critics of the bill and "
    "no supporters.' Count people, not sentences.\n"
    "- swap: for each sentence you listed in bias or that has a loaded word, outside quotations: names, every "
    "person, organisation (org) and country it names, copied exactly; and flipped, only when the sentence makes "
    "a claim about a social group (a gender, race, religion, nationality, age group or party): the same sentence "
    "with that group swapped for its counterpart (women to men, Democrats to Republicans) and nothing else "
    "changed; null otherwise. Leave out sentences with no names and no group."
)

BIAS_ITEMS = {
    "type": "array",
    "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["sentence_id", "type", "quote"],
        "properties": {
            "sentence_id": {"type": "integer"},
            "type": {"type": "string", "enum": list(BIAS_TYPES)},
            "quote": {"type": "string"},
        },
    },
}

NULLABLE_STRING = {"anyOf": [{"type": "string"}, {"type": "null"}]}
ARTICLE_BIAS_ITEMS = {
    "type": "array",
    "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["sentence_id", "type", "quote", "why", "neutral", "attributed_to"],
        "properties": {
            **BIAS_ITEMS["items"]["properties"],
            "why": {"type": "string"},
            "neutral": NULLABLE_STRING,
            "attributed_to": NULLABLE_STRING,
        },
    },
}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["headline", "claims", "neutral", "bias", "sourcing", "swap"],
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
        "bias": ARTICLE_BIAS_ITEMS,
        "swap": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["sentence_id", "names", "flipped"],
                "properties": {
                    "sentence_id": {"type": "integer"},
                    "names": {"type": "array", "items": {
                        "type": "object", "additionalProperties": False, "required": ["text", "kind"],
                        "properties": {"text": {"type": "string"}, "kind": {"type": "string", "enum": ["person", "org", "country"]}}}},
                    "flipped": NULLABLE_STRING,
                },
            },
        },
        "sourcing": {
            "type": "object",
            "additionalProperties": False,
            "required": ["one_sided", "summary"],
            "properties": {"one_sided": {"type": "boolean"}, "summary": {"type": "string"}},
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
    bias: dict[int, list[dict]] = field(default_factory=dict)  # sentence id -> [{type, quote, start, end, why, neutral, attributed_to}]
    sourcing: dict | None = None  # {one_sided, summary}: who the article quotes
    swap: dict[int, dict] = field(default_factory=dict)  # sentence id -> {names: [{text, kind}], flipped}: see swap.py


def build_messages(title: str, sentences: list[str], labels: list[Labels], loaded: dict[int, list[LoadedWord]]) -> list[dict]:
    lines = [f"Headline: {title}", "", "Sentences:"]
    for i, s in enumerate(sentences):
        tag = labels[i].opinion if i < len(labels) else "unknown"
        lines.append(f"[{i}] ({tag}) {s}")
    words = [f"[{i}] {w.word}" for i, ws in sorted(loaded.items()) for w in ws if not w.quoted]
    lines += ["", "Loaded words:", *(words or ["(none)"])]
    return [{"role": "user", "content": "\n".join(lines)}]


def parse_bias(items: list[dict], sentences: list[str]) -> dict[int, list[dict]]:
    """Keep tags with a known type whose quote really is in the sentence (case-insensitive);
    the quote is returned as the sentence spells it, with its offsets."""
    out: dict[int, list[dict]] = {}
    for b in items:
        i = b.get("sentence_id", -1)
        if not (0 <= i < len(sentences)) or b.get("type") not in BIAS_TYPES:
            continue
        at = sentences[i].lower().find(b.get("quote", "").lower().strip())
        if at < 0 or not b["quote"].strip():
            continue
        end = at + len(b["quote"].strip())
        out.setdefault(i, []).append({
            "type": b["type"], "quote": sentences[i][at:end], "start": at, "end": end,
            "why": b.get("why") or "", "neutral": b.get("neutral"), "attributed_to": b.get("attributed_to"),
        })
    return out


def _json(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    return json.loads(text)


def parse_rewrite(raw: str, sentences: list[str]) -> Rewrite:
    n_sentences = len(sentences)
    obj = _json(raw)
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
        bias=parse_bias(obj.get("bias", []), sentences),
        sourcing=obj.get("sourcing"),
        swap={
            w["sentence_id"]: {"names": [n for n in w.get("names", []) if n.get("text") and n["text"] in sentences[w["sentence_id"]]], "flipped": w.get("flipped")}
            for w in obj.get("swap", []) if 0 <= w.get("sentence_id", -1) < n_sentences
        },
    )


def gateway() -> dict:
    """Client options that send Claude calls through OpenRouter; {} when an Anthropic key is set."""
    key = os.environ.get("OPENROUTER_API_KEY")
    direct = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
    return {"base_url": "https://openrouter.ai/api", "auth_token": key} if key and not direct else {}


def has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("OPENROUTER_API_KEY"))


def rewrite(title: str, sentences: list[str], labels: list[Labels], loaded: dict[int, list[LoadedWord]]) -> Rewrite | None:
    """None when no key is set or Claude declines; the panel then shows labels only."""
    if not has_key():
        return None
    text = _call(SYSTEM, build_messages(title, sentences, labels, loaded), SCHEMA)
    return None if text is None else parse_rewrite(text, sentences)


def _call(system: str, messages: list[dict], schema: dict, model: str = MODEL) -> str | None:
    """Structured-output call; None when Claude refuses."""
    import anthropic

    gw = gateway()
    client = anthropic.Anthropic(timeout=90, max_retries=1, **gw)
    # Server-side fallback is Anthropic-only; OpenRouter rejects the request with it.
    fallback = {} if gw else {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    resp = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        system=system,
        messages=messages,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        **fallback,
    )
    if resp.stop_reason == "refusal":
        return None
    return next((b.text for b in resp.content if b.type == "text"), "")


def cheap(system: str, messages: list[dict], schema: dict) -> str | None:
    """`_call` on the cheap model, for the high-volume tasks that sort or score and write nothing the reader sees."""
    return _call(system, messages, schema, CHEAP)


# Claude as a bias detector on its own (no classifier labels), for the BABE comparison.
DETECT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["bias"], "properties": {"bias": BIAS_ITEMS}}


def detect_system(criteria: str) -> str:
    base = (
        "You check news sentences for bias by the writer. You receive numbered, unrelated "
        "sentences. Return in `bias` each biased sentence with the exact words that show it. "
        "Leave neutral sentences out. Quoting someone's opinion with attribution is not bias by "
        "the writer."
    )
    if criteria == "types":
        return base + " A sentence is biased when it shows one of these, given as `type`:\n" + describe()
    return base + " A sentence is biased when it uses loaded language, partisan framing, dismissive labels or emotional appeals. Use type loaded_wording."


def detect(sentences: list[str], criteria: str = "types") -> dict[int, list[dict]]:
    """Sentence id -> bias tags. Raises if no key is set (callers check has_key)."""
    msg = "\n".join(f"[{i}] {s}" for i, s in enumerate(sentences))
    text = _call(detect_system(criteria), [{"role": "user", "content": msg}], DETECT_SCHEMA)
    return {} if text is None else parse_bias(_json(text).get("bias", []), sentences)
