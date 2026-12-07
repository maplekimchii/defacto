# Facts First Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Chrome extension plus a local FastAPI server that shows a news article's factual claims first, marks opinion and loaded words on the page, and can swap the newsChecker classifier for Jev.

**Architecture:** Everything lives in `hackathon/facts-first/` (branch `facts-first` of the hackathon repo). The server (`factsfirst/server.py`, its own uv project) splits an article into sentences, labels each with an engine (local newsChecker models or Jev), explains the most biased sentences with SHAP, and, when an LLM key is set, asks the LLM for a neutral headline, claims and neutral words. The extension (`extension/`, plain JavaScript, no build step) extracts the article with Readability, calls the server from its service worker, draws the side panel, and highlights or rewrites words on the live page.

**Tech Stack:** Python 3.11, FastAPI, uvicorn, transformers, shap, nltk, anthropic SDK; Chrome Manifest V3, Mozilla Readability, CSS Custom Highlight API; pytest, `node --test`.

**Spec:** `facts-first/docs/specs/2026-12-07-facts-first-design.md`

**Layout:** `facts-first/pyproject.toml` (uv project, package `factsfirst`), `facts-first/factsfirst/*.py`, `facts-first/tests/`, `facts-first/extension/`. Paths below are relative to `facts-first/` except in Task 1. newsChecker (`~/Documents/Dev/news-checker/newsChecker`) is changed only by Task 1: its trained models are read from disk, and its `src.data.load_splits` is imported only by the Jev evaluation (via `NEWSCHECKER_DIR`).

## Global Constraints

- Branch `facts-first` of `~/Documents/Dev/hackathon` (Task 1: branch `hackathon/facts-first` of newsChecker). No Claude attribution in commits.
- Server listens on `http://localhost:8000`; the extension's only host permission is `http://localhost:8000/*`.
- Keys come later. `ANTHROPIC_API_KEY` and `TYPESAFE_API_KEY` are read from the environment; without them the server still answers, with `neutral`, `claims` and neutral words set to `null`, and the Jev engine returns HTTP 503 "TYPESAFE_API_KEY not set".
- Models: binary `$NEWSCHECKER_DIR/models/exp1_binary`, opinion `$NEWSCHECKER_DIR/models/exp2_opinion/checkpoint-393`; `NEWSCHECKER_DIR` defaults to `~/Documents/Dev/news-checker/newsChecker`.
- Device: `mps` when available, else `cuda`, else `cpu`.
- Panel must appear within about 10 seconds on a typical article (spec anti-goal).
- UI copy: claims section is titled "Claims in this article" and carries the note "Claims as stated in the article, not checked for truth." Other copy left to the builder.
- Jev: `POST https://api.typesafe.ai/v1/systemone`, header `Authorization: Bearer <key>`, body `{"model": "jev-1.13.0", "state": <str>, "questions": {id: {"type": "choice", "instructions": str, "criteria": {key: description}}}}`; reply `{"answers": {id: {"choice": key, "confidence": float, "probabilities": {key: float}}}}`. Format taken from `verusiq-demo/ingest/src/verusiq_ingest/jev.py`; check docs.typesafe.ai for the per-request question limit.
- LLM (Claude's call): Anthropic SDK, model `claude-haiku-5-5`, one call per article. Check the current Claude API reference before writing the call.
- Limits (Claude's calls): at most 150 sentences per article (the rest are dropped and `truncated: true` is set); SHAP runs on the 5 most biased flagged sentences, keeping each one's top 3 positively scored words.

## Review Focus

- Text that differs between Readability's copy and the live page (non-breaking spaces, curly vs straight quotes, line breaks inside a sentence): the sentence must still be found. Test in Task 7.
- A sentence split across several text nodes (a link or `<em>` inside it): highlight and replacement must span the nodes. Test in Task 7.
- The server not running: the panel says how to start it, instead of spinning. Manual check in Task 6.
- An empty or near-empty body (Readability found nothing, or a paywall stub): the server answers 400 "no sentences" and the panel shows the paste box. Test in Task 5.
- A very long article: capped at 150 sentences with `truncated: true` shown in the panel. Test in Task 5.

---

### Task 1: Clean outlet names (newsChecker) and set up the facts-first project

Run in `~/Documents/Dev/news-checker/newsChecker` with its `.venv`, except Step 5.

**Files:**
- Modify: `src/data.py` (where the harmonized schema's `outlet` is set)
- Modify: `requirements.txt`
- Test: `tests/test_data.py`

**Interfaces:**
- Produces: `normalize_outlet(name: str) -> str` in `src/data.py`.

- [ ] **Step 1: Write the failing test**

```python
from src.data import normalize_outlet

def test_normalize_outlet_merges_duplicates():
    assert normalize_outlet("The Federalist") == normalize_outlet("Federalist")
    assert normalize_outlet("The Daily Beast") == normalize_outlet("Daily Beast")
    assert normalize_outlet("Huffpost") == normalize_outlet("HuffPost")
    assert normalize_outlet("Fox News") == "Fox News"
```

- [ ] **Step 2: Run it and see it fail**

Run: `.venv/bin/pytest tests/test_data.py -k normalize_outlet`
Expected: FAIL, `ImportError` for `normalize_outlet`.

- [ ] **Step 3: Implement `normalize_outlet` and apply it when harmonizing**

Strip a leading "The ", then map case-insensitively to one canonical spelling (keep the more common spelling: "Federalist", "Daily Beast", "HuffPost"). Apply it wherever `data.py` fills `outlet`.

- [ ] **Step 4: Run tests, rebuild data, confirm no duplicates**

Run: `.venv/bin/pytest -q && .venv/bin/python -m src.data --build --skip-mbic && grep -c -i federalist data/processed/splits_meta.json`
Expected: tests pass; the outlet list in `splits_meta.json` has one Federalist, one Daily Beast and one HuffPost entry.

- [ ] **Step 5: Add `protobuf` to newsChecker's `requirements.txt` and commit there. Then create `facts-first/pyproject.toml` (uv project `factsfirst`; deps torch, transformers==4.46.3, sentencepiece, protobuf, shap, nltk, fastapi, uvicorn, anthropic; dev pytest, httpx), `uv sync`, and commit in the hackathon repo.**

```bash
git add src/data.py tests/test_data.py requirements.txt
git commit -m "fix: merge duplicate outlet names; add server and tokenizer deps"
```

### Task 2: Local engine

**Files:**
- Create: `factsfirst/engines.py`
- Test: `tests/test_engines.py`

**Interfaces:**
- Produces:
  - `Labels` dataclass: `biased_prob: float`, `opinion: str` (`"factual" | "somewhat" | "opinionated"`), `opinion_probs: dict[str, float]`.
  - `pick_device() -> str`.
  - `to_labels(biased_probs: list[float], opinion_probs: list[list[float]]) -> list[Labels]` (opinion index order `factual, somewhat, opinionated`, matching newsChecker's `configs/exp2_opinion.yaml`).
  - `LocalEngine(binary_dir: str, opinion_dir: str)` (plus `LocalEngine.from_env()`) with `classify(sentences: list[str]) -> list[Labels]`, batching like newsChecker's `BiasAnalyzer._score`.

- [ ] **Step 1: Write the failing test**

```python
from factsfirst.engines import to_labels

def test_to_labels_picks_argmax_opinion():
    out = to_labels([0.9, 0.1], [[0.1, 0.2, 0.7], [0.8, 0.1, 0.1]])
    assert out[0].biased_prob == 0.9 and out[0].opinion == "opinionated"
    assert out[1].opinion == "factual"
    assert out[1].opinion_probs == {"factual": 0.8, "somewhat": 0.1, "opinionated": 0.1}
```

- [ ] **Step 2: Run it and see it fail** — `uv run pytest tests/test_engines.py`, expect `ModuleNotFoundError`.
- [ ] **Step 3: Implement `Labels`, `pick_device`, `to_labels`, `LocalEngine`.**
- [ ] **Step 4: Run the test (PASS), then a real smoke check**

Run: `uv run python -c "from factsfirst.engines import LocalEngine as E; e=E.from_env(); print(e.classify(['The senator slammed the reckless bill.','The bill passed 52 to 48.']))"`
Expected: the first sentence has the higher `biased_prob`; the second is `factual`.

- [ ] **Step 5: Commit** — `git commit -m "feat: add local engine for both classifiers"`

### Task 3: Loaded words

**Files:**
- Create: `factsfirst/highlight.py`
- Test: `tests/test_highlight.py`

**Interfaces:**
- Consumes: `pick_device()` from Task 2.
- Produces:
  - `LoadedWord` dataclass: `word: str`, `start: int`, `end: int` (character offsets in the sentence), `score: float`, `neutral: str | None = None`.
  - `merge_tokens(text: str, tokens: list[str], values: list[float]) -> list[LoadedWord]`: joins SHAP's subword tokens back into whole words of `text`, summing their scores; offsets index into `text`.
  - `Highlighter(binary_dir: str)` (plus `Highlighter.from_env()`) with `loaded_words(text: str, top_k: int = 3) -> list[LoadedWord]`, positive scores only, highest first. The SHAP explainer is built once in `__init__` (unlike newsChecker's `src/explain.py`, which reloads the model per call).

- [ ] **Step 1: Write the failing tests**

```python
from factsfirst.highlight import merge_tokens

def test_merge_tokens_joins_subwords_with_offsets():
    text = "Senator slammed the reckless bill."
    tokens = ["", "Senator", " sla", "mmed", " the", " reckless", " bill", ".", ""]
    values = [0, 0.1, 0.3, 0.2, 0.0, 0.6, 0.05, 0.0, 0]
    words = {w.word: w for w in merge_tokens(text, tokens, values)}
    assert abs(words["slammed"].score - 0.5) < 1e-9
    assert text[words["reckless"].start:words["reckless"].end] == "reckless"

def test_merge_tokens_skips_punctuation():
    words = merge_tokens("Bad.", ["Bad", "."], [0.4, 0.9])
    assert [w.word for w in words] == ["Bad"]
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.** Walk `text` with a cursor, matching each token's stripped form to find offsets; tokens that add no letters (special tokens, punctuation) contribute nothing.
- [ ] **Step 4: Run tests (PASS); time one real sentence**

Run: `uv run python -c "import time;from factsfirst.highlight import Highlighter as H;h=H.from_env();t=time.time();print(h.loaded_words('The senator slammed the reckless, disastrous bill.'));print(time.time()-t)"`
Expected: "slammed", "reckless" or "disastrous" among the words; note the seconds. If one sentence takes over 1.5 s, lower SHAP's `max_evals` and record the value used.

- [ ] **Step 5: Commit** — `git commit -m "feat: add SHAP loaded-word extraction"`

### Task 4: Jev and LLM clients (key-gated)

**Files:**
- Create: `factsfirst/jev.py`, `factsfirst/rewrite.py`
- Test: `tests/test_jev.py`, `tests/test_rewrite.py`

**Interfaces:**
- Consumes: `Labels` (Task 2), `LoadedWord` (Task 3).
- Produces:
  - `factsfirst/jev.py`: `JevError(Exception)`; `build_request(sentences: list[str]) -> dict` with two questions per sentence, ids `b{i}` (criteria `biased`, `non-biased`) and `o{i}` (criteria `factual`, `somewhat`, `opinionated`), each sentence's text in its question's `instructions`, `state` set to the whole article; `parse_response(resp: dict, n: int) -> list[Labels]` (biased_prob from `probabilities["biased"]`, falling back to `confidence` when `choice == "biased"`); `JevEngine(key: str)` with `classify(sentences) -> list[Labels]`, POSTing with `urllib.request` and raising `JevError` on any failure or empty `answers`.
  - `factsfirst/rewrite.py`: `Rewrite` dataclass: `headline: str`, `claims: list[dict]` (`{"text": str, "source_ids": list[int]}`), `neutral: dict[int, dict[str, str]]` (sentence id → loaded word → neutral word); `build_messages(title: str, sentences: list[str], labels: list[Labels], loaded: dict[int, list[LoadedWord]]) -> list[dict]`; `parse_rewrite(raw: str, n_sentences: int) -> Rewrite` (tolerates code fences, drops claims whose `source_ids` are out of range); `rewrite(title, sentences, labels, loaded) -> Rewrite | None` (returns `None` when `ANTHROPIC_API_KEY` is unset).

- [ ] **Step 1: Write the failing tests**

```python
from factsfirst.jev import build_request, parse_response

def test_build_request_two_questions_per_sentence():
    body = build_request(["A.", "B."])
    assert set(body["questions"]) == {"b0", "o0", "b1", "o1"}
    assert set(body["questions"]["o1"]["criteria"]) == {"factual", "somewhat", "opinionated"}

def test_parse_response_maps_probabilities():
    resp = {"answers": {
        "b0": {"choice": "biased", "confidence": 0.8, "probabilities": {"biased": 0.8, "non-biased": 0.2}},
        "o0": {"choice": "somewhat", "confidence": 0.6, "probabilities": {"factual": 0.3, "somewhat": 0.6, "opinionated": 0.1}}}}
    [lab] = parse_response(resp, 1)
    assert lab.biased_prob == 0.8 and lab.opinion == "somewhat"
```

```python
from factsfirst.rewrite import parse_rewrite

def test_parse_rewrite_drops_bad_source_ids_and_fences():
    raw = '```json\n{"headline": "Council passes budget", "claims": [{"text": "Vote was 7-4.", "source_ids": [0]}, {"text": "x", "source_ids": [99]}], "neutral": {"1": {"slashes": "cuts"}}}\n```'
    r = parse_rewrite(raw, n_sentences=2)
    assert r.headline == "Council passes budget"
    assert [c["text"] for c in r.claims] == ["Vote was 7-4."]
    assert r.neutral == {1: {"slashes": "cuts"}}
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement both modules.** The LLM prompt asks for JSON only: a neutral headline; short factual claims, each with the ids of the sentences it comes from; and, for each given loaded word, one neutral replacement that fits the sentence grammatically.
- [ ] **Step 4: Run tests (PASS).** Live calls wait for keys.
- [ ] **Step 5: Commit** — `git commit -m "feat: add Jev engine and LLM rewrite clients"`

### Task 5: Analyze server

**Files:**
- Create: `factsfirst/server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: Tasks 2–4.
- Produces: `app` (FastAPI). `POST /analyze` with body `{"title": str, "text": str, "engine": "local" | "jev"}` returns:

```json
{
  "engine": "local",
  "truncated": false,
  "headline": {"original": "…", "neutral": "… or null"},
  "sentences": [{"id": 0, "text": "…", "biased_prob": 0.91, "opinion": "opinionated",
                 "loaded": [{"word": "slammed", "start": 12, "end": 19, "score": 0.4, "neutral": "criticized or null"}]}],
  "claims": [{"text": "…", "source_ids": [0]}],
  "disagreements": [0]
}
```

`claims` is `null` without an LLM key. `GET /health` returns `{"ok": true, "llm": bool, "jev": bool}`. Also `disagreements(sentences: list[dict], claims: list[dict] | None) -> list[int]`: ids with `biased_prob >= 0.5` that appear in any claim's `source_ids`, sorted. Engines and the highlighter load once at startup; tests inject stubs through `app.state`.

- [ ] **Step 1: Write the failing tests** (FastAPI `TestClient`, stub engine returning fixed `Labels`, stub highlighter, no LLM key)

```python
def test_analyze_returns_labelled_sentences(client):
    r = client.post("/analyze", json={"title": "T", "text": "One fact here. A reckless claim.", "engine": "local"})
    body = r.json()
    assert r.status_code == 200 and len(body["sentences"]) == 2
    assert body["claims"] is None and body["headline"]["neutral"] is None

def test_analyze_rejects_empty_text(client):
    r = client.post("/analyze", json={"title": "T", "text": "   ", "engine": "local"})
    assert r.status_code == 400 and r.json()["detail"] == "no sentences"

def test_analyze_truncates_long_articles(client):
    text = " ".join(f"Sentence {i}." for i in range(200))
    body = client.post("/analyze", json={"title": "T", "text": text, "engine": "local"}).json()
    assert len(body["sentences"]) == 150 and body["truncated"] is True

def test_jev_without_key_is_503(client, monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    r = client.post("/analyze", json={"title": "T", "text": "A. B.", "engine": "jev"})
    assert r.status_code == 503

def test_disagreements():
    sents = [{"id": 0, "biased_prob": 0.9}, {"id": 1, "biased_prob": 0.2}]
    assert disagreements(sents, [{"text": "x", "source_ids": [0, 1]}]) == [0]
    assert disagreements(sents, None) == []
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement `factsfirst/server.py`.** Sentence split with `nltk.sent_tokenize` (download `punkt_tab` once at startup as newsChecker's `_ensure_punkt` does). CORS is not needed (the extension's service worker calls with host permission).
- [ ] **Step 4: Run tests (PASS), then time a real article**

Run: `uv run uvicorn factsfirst.server:app --port 8000` and, in another shell, `curl -s -X POST localhost:8000/analyze -H 'content-type: application/json' -d @tests/fixtures/article.json -w '\n%{time_total}\n' | tail -1`, with `tests/fixtures/article.json` holding about 30 sentences of a real news article.
Expected: under 10 seconds after the first warm-up call.

- [ ] **Step 5: Commit** — `git commit -m "feat: add analyze server"`

### Task 6: Extension shell and side panel

**Files:**
- Create: `extension/manifest.json`, `extension/background.js`, `extension/content.js`, `extension/sidepanel.html`, `extension/sidepanel.js`, `extension/sidepanel.css`, `extension/vendor/Readability.js` (copied from the `@mozilla/readability` npm package, with its license header)

**Interfaces:**
- Consumes: `/analyze` and `/health` from Task 5.
- Produces (messages used by Task 7):
  - panel → content: `{type: "extract"}` → `{title, text} | {error: "no-article"}`.
  - panel → background: `{type: "analyze", title, text, engine}` → `/analyze` JSON or `{error}`.
  - panel → content: `{type: "apply", result, neutralWording: bool, factsFirst: bool}`.
  - background context menu "Analyze selection" sends the selected text to the panel as `{type: "selection", text}`.

- [ ] **Step 1: Write `manifest.json`** (MV3; permissions `sidePanel`, `activeTab`, `scripting`, `contextMenus`, `storage`; host permission `http://localhost:8000/*`; content scripts `vendor/Readability.js`, `textmap.js`, `content.js` in that order on `<all_urls>`, run at `document_idle`).
- [ ] **Step 2: Build the panel** per the spec's "How it behaves" (neutral headline with the original struck through, claims with the "not checked for truth" note, opinion bar, loaded sentences, disagreements, engine switch, facts-first and neutral-wording toggles). Clicking a claim asks the content script to scroll to its first source sentence.
- [ ] **Step 3: Handle failure states in the panel:** server unreachable → "Start the server: `uv run uvicorn factsfirst.server:app --port 8000`"; `no-article` or HTTP 400 → paste box that sends the pasted text to `analyze`; HTTP 503 for Jev → "Jev key not set" and the switch falls back to local.
- [ ] **Step 4: Manual check.** Load unpacked in `chrome://extensions`; on a news article from each of two outlets the panel fills; with the server stopped the start message shows; on a page with no article the paste box shows; "Analyze selection" works. Run once with an ad blocker on.
- [ ] **Step 5: Commit** — `git commit -m "feat: add extension shell and side panel"`

### Task 7: Highlighting, neutral wording and facts-first on the page

**Files:**
- Create: `extension/textmap.js` (classic script; also `module.exports` when `module` exists, so Node can test it)
- Modify: `extension/content.js`
- Test: `extension/textmap.test.js` (run with `node --test extension/`)

**Interfaces:**
- Consumes: the `apply` message from Task 6; sentence `text` and `loaded[].start/end` from Task 5.
- Produces: `locate(chunks: string[], sentence: string) -> {start: [chunkIndex, offset], end: [chunkIndex, offset]} | null` — finds `sentence` across consecutive text chunks, comparing with whitespace collapsed (including ` `) and curly quotes and dashes folded to plain ones, and returns positions in the original chunks. `locateSpan(chunks, sentence, start, end)` returns the same shape for a character span inside the sentence.

- [ ] **Step 1: Write the failing tests**

```js
const test = require("node:test");
const assert = require("node:assert");
const { locate, locateSpan } = require("./textmap.js");

test("finds a sentence split across nodes", () => {
  const chunks = ["Intro. The senator ", "slammed", " the bill. Outro."];
  assert.deepStrictEqual(locate(chunks, "The senator slammed the bill."), { start: [0, 7], end: [2, 10] });
});

test("tolerates nbsp and curly quotes", () => {
  const chunks = ["He said “no” again."];
  assert.ok(locate(chunks, 'He said "no" again.'));
});

test("returns null when absent", () => {
  assert.strictEqual(locate(["Nothing here."], "Missing sentence."), null);
});

test("locates a word inside a split sentence", () => {
  const chunks = ["The senator ", "slammed", " the bill."];
  assert.deepStrictEqual(locateSpan(chunks, "The senator slammed the bill.", 12, 19), { start: [1, 0], end: [1, 7] });
});
```

- [ ] **Step 2: Run and see them fail** — `node --test extension/`.
- [ ] **Step 3: Implement `textmap.js`.**
- [ ] **Step 4: Run tests (PASS).**
- [ ] **Step 5: Implement the page effects in `content.js`:** collect the article area's text nodes with a `TreeWalker`; highlight loaded words with `CSS.highlights` (one highlight for loaded words, one for the sentence a claim click scrolls to); neutral wording replaces the word's text in its node(s), keeps `{node, originalText}` for exact restore, and adds a hover title with the original; facts-first blurs the common ancestor of the first and last located sentences and the largest image above or inside it, with a "Show the article" button. Skip, without throwing, sentences `locate` cannot find or whose nodes were removed by the site.
- [ ] **Step 6: Manual check** on the two Task 6 articles: highlights match the panel; neutral wording on, then off, leaves the page text byte-identical (compare `document.body.innerText` before and after); facts-first blur covers the body and hero image.
- [ ] **Step 7: Commit** — `git commit -m "feat: highlight and neutralise loaded words on the page"`

### Task 8: Jev evaluation (needs `TYPESAFE_API_KEY`)

**Files:**
- Create: `factsfirst/baseline_jev.py`
- Writes: `results/` (raw responses gitignored; the summary JSON is committed)

**Interfaces:**
- Consumes: `JevEngine`, `build_request` (Task 4); `load_splits` from newsChecker's `src/data.py` (sys.path from `NEWSCHECKER_DIR`).
- Produces: `results/baseline_jev_<timestamp>.json` in the same shape as `baseline_llm`'s (`model`, `n`, `metrics.macro_f1`, `metrics.biased_f1`, `classification_report`, `confusion_matrix`), plus opinion-task metrics on the opinion test split.

- [ ] **Step 1:** Without the key, `python -m factsfirst.baseline_jev` prints a skip message and exits 0 (same behaviour as `baseline_llm`). Write that as a test.
- [ ] **Step 2: Implement.** Send the whole test split in batches within Jev's question limit; record raw responses under `results/` so reruns are free.
- [ ] **Step 3: With the key, run it** on the full binary test split (312 sentences) and the opinion test split (263), and write `RESULTS.md` with the local model's test scores (from newsChecker's `results/binary_*.json`) and Jev's side by side.
- [ ] **Step 4: Commit** — `git commit -m "feat: add Jev baseline evaluation"`

### Task 9: Demo evidence

- [ ] **Step 1:** Run the outlet-holdout ablation (`python -m src.ablations --kind outlet`) in newsChecker on the cleaned data. If it is too slow on the Mac, run it on a cloud GPU or limit it to the three largest outlets, and say which in `RESULTS.md`.
- [ ] **Step 2:** Pick three articles on one event from three outlets, one not in BABE. Save their text under `tests/fixtures/demo/` and check each in the extension end to end with both keys set.
- [ ] **Step 3:** Write `README.md` (server, extension, keys) and update the spec's "Current state" with the final numbers. Commit — `git commit -m "docs: demo results and setup"`
