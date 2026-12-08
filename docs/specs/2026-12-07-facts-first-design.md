# Facts First (hackathon idea #17): design

Date: 2026-12-07. Showcase: Monday 2026-12-14. Builder: Sean, solo. Key contact: Vamsi Kondabala.
Working name "Facts First" is Claude's call.

## Intent and why

Idea #17 on the AXL hackathon list: people read ready-made narratives from feeds tuned for attention and lose both the facts and their own judgment. A browser extension shows the article's facts first, so the reader forms a view before reading the framing, and tones down sensational headlines.

Sean already has newsChecker (`~/Documents/Dev/news-checker/newsChecker`), a research project that classifies news sentences as biased or not and as factual, somewhat or opinionated, with SHAP word highlights. It is the head start and the thing that separates this from an LLM wrapper: a trained, measured, explainable sentence classifier, plus outlet-holdout ablations that test whether it learned bias or just learned which outlet wrote the sentence.

Sean picked this over #26 (Scrubber) on 2026-12-07.

## Goals

1. On a news article page, one click opens a side panel with: a neutral rewrite of the headline, a list of short factual claims each linked back to the sentence it came from, and the article's sentences marked factual, somewhat or opinionated, with loaded words highlighted.
2. A "facts first" mode hides the article body and hero image on the page until the reader has seen the facts and clicks to reveal it.
3. The demo shows something an LLM alone would not: where the classifier and the LLM disagree, and how well the classifier holds up on outlets it never saw.

## Non-goals

Left/right political direction. Checking whether claims are true. Getting text past paywalls. Rewriting or generating thumbnails (the hero image is blurred, not replaced). Languages other than English. Accounts, settings sync, Chrome Web Store publishing. Sites with paywalls or heavy scripts that Readability cannot parse.

## Anti-goals

- Presenting extracted claims as verified facts. They are "factual claims as stated in the article", and the UI says so.
- The classifier being decoration while the LLM does all the work.
- A panel that takes longer than about 10 seconds to appear on a typical article.

## Constraints

- One week, one builder, demo on Sean's Mac (Apple M5, 24 GB).
- Models run locally on the Mac's GPU (MPS). Measured: the binary model trained in about 10 minutes there.
- The LLM API key stays on the local server, never in the extension.

## Current state (measured 2026-12-07)

- Binary model (biased / non-biased), DeBERTa-v3-base: test macro F1 0.857 (312 sentences). Saved at `models/exp1_binary`.
- Opinion model (factual / somewhat / opinionated): training ran out of GPU memory after epoch 3, so `models/exp2_opinion/checkpoint-393` is used. Test macro F1 0.757 (263 sentences; F1 factual 0.860, somewhat 0.628, opinionated 0.781).
- newsChecker branch `hackathon/facts-first`: outlet names merged (`normalize_outlet`), `protobuf` pinned.
- Outlet holdout ablation (9 outlets with at least 50 sentences): held-out macro F1 0.796 against 0.869 in distribution, mean gap 0.074; significant (p < 0.05) for 5 of 9 outlets; largest for Reuters (0.135). Table in `RESULTS.md`.
- Bias types (`factsfirst/biases.py`, six types one article can show): Claude tags each biased sentence with a type and the words behind it; Jev uses the list as its definition of "biased". `factsfirst.baseline` scores Jev or Claude on BABE with the one-line definition or the list (A/B); run 2026-12-08, the engines tie (see `RESULTS.md`). Claude runs through OpenRouter (`OPENROUTER_API_KEY` in `.env`).
- Server: 30-sentence article in 4.3 s warm with the local engine, no LLM.
- Extension: side panel, page highlights, neutral wording and Facts first blur work in headless Chromium on a test page; not yet checked in real Chrome on real articles.
- Scores in `RESULTS.md`.

## Approaches

**A. Chrome extension plus a local Python server (proposed).** A FastAPI server on the Mac imports newsChecker's `BiasAnalyzer` and calls the LLM. The extension extracts the article and draws the panel. Reuses newsChecker as is; simplest path.

**B. Classifier in the browser (ONNX, transformers.js), LLM through a small server.** Portable, no Python at demo time. DeBERTa-v3 export and in-browser speed are unknowns; a week is too short to absorb them.

**C. LLM only.** Fastest to build but drops newsChecker, so it is the crowded "LLM news summariser" with nothing to set it apart.

Picked: A (Sean, 2026-12-07).

## How it behaves

1. Sean opens a news article and clicks the extension icon. Chrome's side panel opens with a loading state.
2. The panel shows, top to bottom:
   - the neutral headline, with the original headline beneath it, struck through;
   - "Claims in this article": the factual claims, each a short sentence; clicking one scrolls the page to its source sentence and highlights it;
   - "How it's written": a bar of the article's sentences coloured by opinion class (opinion model), then "Loaded sentences": sentences the binary model flags as biased, with the words that drove the flag highlighted (SHAP on the binary model, as `src/explain.py` already does). (Claude's call: reuses existing code, and matches the disagreement section, which also uses the binary model.)
   - "Where the model and the AI disagree": sentences the classifier flags as biased that the LLM used as a source for a claim.
3. In facts-first mode (toggle in the panel, on by default) the page's article body and hero image are blurred until the reader clicks "Show the article".
4. On the page itself (Sean's decision): loaded words in flagged sentences are highlighted. A "Neutral wording" toggle replaces each with a neutral word suggested by the LLM ("slammed" becomes "criticized"), underlined, with the original shown on hover. Turning it off restores the original text.
5. When the article can't be read: if Readability finds no article (or the text sits behind a paywall and never reaches the page), the panel says so and offers a box to paste the text. The user can also select text and choose "Analyze selection" from the right-click menu.
6. An engine switch in the panel picks the sentence classifier: "newsChecker" (local) or "Jev" (TypeSafe). Both return the same labels and probabilities. (Sean's decision.)

```
┌ Facts First ──────────────────┐
│ City council approves 2027     │
│ transit budget                 │
│ ~~Council SLASHES transit in~~ │
│ ~~shock vote~~                 │
│                                │
│ Claims in this article         │
│ • Council voted 7–4 on Tues…  ↗│
│ • Budget is $412M, down 6%…   ↗│
│                                │
│ How it's written               │
│ ▓▓░░▓▒▒░░░▓░  8 of 31 opinion  │
│ "a reckless, shock cut…"       │
│                                │
│ Model vs AI disagree (2)       │
└────────────────────────────────┘
```

## How it is built

- **Extension (Manifest V3).** Content script runs Mozilla Readability on the page to get title, text and the article element. Side panel via `chrome.sidePanel`. Calls `http://localhost:8000/analyze`. Facts-first mode adds a blur style to the Readability-identified article container and its lead image.
- **Server (FastAPI, in the newsChecker venv).** `POST /analyze {title, text}`:
  1. Split into sentences with newsChecker's nltk path and score each with both models (binary and opinion).
  2. SHAP highlights only for flagged sentences, capped (for example the top 5), because SHAP is slow.
  3. One LLM call with the numbered sentences and their labels. Returns JSON: neutral headline, and claims as `{text, source_sentence_ids}`.
  4. Disagreements: claims whose source sentences the binary model flagged as biased.
- **Highlighting on the page.** Readability works on a copy of the page, so the content script finds each flagged sentence again in the live page by walking its text nodes (a sentence may span several nodes, for example a link inside it). Highlights use the CSS Custom Highlight API, which marks text ranges without changing the page's elements, so the site's own scripts keep working. Neutral wording does edit text nodes; the original text is kept so the toggle restores it exactly. SHAP scores subword tokens; they are merged back into whole words before choosing which words to mark.
- **Ad blockers and page restrictions.** Requests to the local server go from the extension's service worker, not from the page, so the page's Content-Security-Policy and ad-block filter lists do not apply to them.
- **Jev engine.** Jev (TypeSafe, `https://api.typesafe.ai/v1/systemone`, docs at docs.typesafe.ai) answers `choice` questions with probabilities. One request per article: each sentence is a question with the choices biased / non-biased (and, in a second question per sentence, factual / somewhat / opinionated). Jev cannot write text, so the headline, claims and neutral words still come from the LLM. The per-request question limit is unknown; check the docs and batch if needed. VerusIQ's ingest code (`verusiq-demo/ingest/src/verusiq_ingest/jev.py`) shows the request format.
- **Jev evaluation.** A `src/baseline_jev.py` in the style of `src/baseline_llm.py` runs Jev on the BABE test split, so its macro F1 sits next to the local model's in `RESULTS.md`. This is the "does our model hold up?" evidence.
- **Keys.** The LLM key and the TypeSafe key come later (Sean). Everything that needs no key is built first; the LLM and Jev parts are switched off until their key is set.
- **Data.** Nothing stored. Each click analyses fresh.

## Demo plan

Three articles on the same event from three outlets, one of them an outlet BABE never saw. Show the panel on each, the disagreement list, and one slide with the outlet-holdout ablation result as the honest answer to "does it work on new sources?".

## Risks

- SHAP speed on the Mac may break the 10-second budget; the cap and caching per sentence are the levers.
- Readability misses the article on some sites; pick demo articles that work.
- The ablation may show the model leans on outlet fingerprints. That is still a good demo point if presented honestly.

## Left to the builder

Visual design of the panel, LLM choice and prompt (check the current Claude API reference), exact SHAP cap, whether to finish the opinion model's last epochs on a cloud GPU, extension icon and copy.
