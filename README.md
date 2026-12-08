# Facts First

A Chrome side panel that reads the news article in the current tab and shows, before
the article itself: the claims it makes, how much of it is opinion, which sentences use
loaded language and which words did it. On the page, loaded words are highlighted and
can be swapped for neutral wording; "Facts first" blurs the article until you choose to
read it.

Two classifiers from [newsChecker](https://github.com/maplekimchii/newsChecker)
(DeBERTa-v3-base, trained on BABE) do the labelling locally. Claude (`claude-opus-5-5`)
writes the claims, the neutral headline and the neutral replacements. Jev (TypeSafe)
is a switchable second engine, and the evaluation baseline (`RESULTS.md`).

## Layout

- `factsfirst/`: FastAPI server. `engines.py` (local classifiers), `highlight.py` (SHAP
  loaded words), `rewrite.py` (Claude), `jev.py` (Jev), `server.py` (`/health`, `/analyze`),
  `biases.py` (bias types Claude tags and Jev judges by), `baseline.py` (Jev or Claude on BABE's
  test split, with the bias-type A/B).
- `extension/`: MV3 extension. Side panel in React + Astryx (`src/`); content script,
  text mapping and Readability in `public/`.
- `docs/`: design spec and plan. `RESULTS.md`: scores.

## Run it

Needs the trained models in a newsChecker checkout (`models/exp1_binary`,
`models/exp2_opinion/checkpoint-393`). Default path `~/Documents/Dev/news-checker/newsChecker`;
override with `NEWSCHECKER_DIR`.

```bash
# server (port 8000; first call loads models, ~7 s)
# keys go in .env (git-ignored), both optional:
#   OPENROUTER_API_KEY=...   Claude via OpenRouter: claims, neutral headline and wording
#                            (ANTHROPIC_API_KEY also works and takes priority)
#   TYPESAFE_API_KEY=...     Jev engine
uv run --env-file .env uvicorn factsfirst.server:app --port 8000

# extension
cd extension && npm install && npm run build
```

In Chrome: `chrome://extensions`, Developer mode on, "Load unpacked", pick `extension/dist`.
Open an article, click the Facts First icon. Right-click selected text, "Analyze selection",
for pages where extraction fails (paywalls, odd layouts); or paste text in the panel.

Without a Claude key the panel shows the classifier view only (no claims,
"Neutral wording" disabled). Without `TYPESAFE_API_KEY` the Jev switch falls back to local
with a notice.

## Test

```bash
uv run pytest                       # server
cd extension && npm test            # text mapping
uv run --env-file .env python -m factsfirst.baseline --engine jev --criteria types    # or plain
uv run --env-file .env python -m factsfirst.baseline --engine claude --criteria types
```

## Limits

- Ad blockers: the content script reads the page's own DOM, so blocked ads don't matter.
  Pages that render no article text (paywall stubs, PDFs, chrome:// pages) get the
  "no article" state with the selection and paste fallbacks.
- Neutral wording swaps only words that sit inside one text node; a loaded word split by
  markup stays highlighted but unchanged.
- Labels are about wording, not truth: claims are "as stated in the article, not checked".
