# defacto

A Chrome extension and a desktop web app for reading news with its framing in view.

**On the article page** (extension): a chip and drawer show the claims the article makes, the
loaded words (marked in place, each with a reason and a neutral rewording), which way the
article leans, what other outlets reported that this article did not, how the lead photo
shows its subject, and your own 1 to 5 bias rating next to defacto's. On X, "Scan posts"
marks loaded wording in posts (experimental).

**Five views in the app.** Today: a feed of story cards, each teased with what only one outlet (failing that, only one side's outlets) reported, the one Claude picks as mattering most when there are several; the top stories are rewritten ahead of the reader and the feed pulls itself again when 30 minutes old (when Claude cannot be reached or the account has no credit, the feed says so and waits ten minutes before trying again); the feed opens with "Which side wrote this?", the opening of an article with its outlet hidden, which the reader places left, centre or right before the outlet and defacto's reading are shown; a story that two or more outlets on one side cover and none on the other is badged, and "Blind spots" lists those stories. Read: the story rewritten in full from up to 12 outlets, supported facts first, with every outlet covering it listed (tap one to read its own article in the app); a five-step slider tells the same story as a left- or right-leaning outlet would: it rewords, adds background and leaves facts out, and the page shades the reworded phrases, underlines what was added (from Claude's own knowledge, not checked) and lists the neutral sentences left out (four extra Claude calls per story, saved with the rewrite); a switch tints each sentence by which side's outlets reported it, without moving the text. The story's photo follows the slider: at neutral, the photo an outlet on each side chose, side by side; slid left or right, that side's photo (each article's own lead photo, no model involved). Chart: the reader picks what goes across, up and (for a 3D view) in depth, from left-right lean, economic lean, social lean, loaded wording (the share of an outlet's own sentences the local model flags) opinion (the share the second local model does not label factual) and story choice (which side's outlets cover the same stories as an outlet, a second reading of lean that uses no text and no Claude, gathered at each feed pull); it opens on the 3D view, with two flat ready-made charts beside it (lean against loaded wording, Claude against our model); the 3D view opens from above, tips down as the dots rise, and turns by drag. The chart can count all of an outlet's articles, only its news reports or only its opinion pieces (a piece filed under opinion, or one where at least half of the writer's sentences are not plain fact); it shows the 95% range of an outlet's place when its dot is pointed at, and states how many outlets' text-only lean lands on the side AllSides rates them. Your reading: every article the reader opened as a dot in its own 3D view (lean across, loaded wording up, opinion in depth) with the reader's average, above the list of what they read and the switch that adds every opened article. Your feeds: which outlets' headlines Google News, X, Reddit and other personalised feeds put on the reader's screen (noted by the extension's `served.js`), against what the outlets published by RSS.

**In the app** (`http://localhost:8000/app`): stories several outlets are covering right now
(from the outlets' own RSS feeds), any story as one neutral brief in which every sentence
names the outlets that reported it, and a chart of outlets (lean against loaded wording, or economic against social lean) with
your own dot: the average of the news articles you read. Any one outlet's article can also be read inside the app: its text shows at once, then a control switches between the text as written and with loaded wording swapped for neutral words (quotes untouched), and a switch turns the highlight on those words on or off. The outlet's own promotion lines (links in capitals, sign-up and app prompts) are removed before the text is shown or scored. A bar pinned to the top of the article gives its lean, loaded-wording share and opinion share.

**Lean is read from the text, not the masthead.** Claude gets the article with outlet names
removed and must quote the words it judged by. On 300 articles from outlets a trained model
never saw (Baly et al. 2020, media split) this scores 57% against 37 to 51% for the paper's
trained models, and when it says left or right it agrees with the label 94% of the time
(`RESULTS.md`). The two-axis placement has no ground truth: it is an estimate.

Two classifiers from [newsChecker](https://github.com/maplekimchii/newsChecker)
(DeBERTa-v3-base, trained on BABE) do the labelling locally. Claude (`claude-opus-5-5`)
writes the claims, the neutral headline and the neutral replacements, the story
rewrites and their slanted versions, and estimates lean. The two sorting tasks, grouping
headlines into stories and picking the single-outlet fact to show first, run on
`claude-haiku-5-5`, about 40 times cheaper per token. A story keeps its saved rewrite
when more outlets join it, so it is not written again. Jev (TypeSafe)
is a switchable second engine, and the evaluation baseline (`RESULTS.md`).

A third local model gives a second opinion on direction, with no Claude call
(`factsfirst/direction.py`). It is the published left/centre/right classifier
[`matous-volf/political-leaning-politics`](https://huggingface.co/matous-volf/political-leaning-politics)
(CC BY-NC 4.0, non-commercial) with two changes: it reads each paragraph with outlet names
hidden and averages them, and a small calibration layer (`factsfirst/direction.json`)
corrects its habit of calling most news left. `uv run python -m factsfirst.direction` fits
that layer on the saved articles against each outlet's AllSides rating and scores them again.
Checked with each outlet held out of the fit: 22 of 29 outlets land on their rated side, 1
on the opposite side (Claude: 22 of 27, none opposite), but only 59% of single articles
match their outlet's side, so it is a reading of outlets more than of one article. It has
no check that a text is political. The app shows it on the article meter ("Our model"),
still there when Claude cannot be reached, and on the chart as an axis and the preset
"Claude against our model".

`notebooks/train_direction.ipynb` trains the next version on a Colab GPU: ModernBERT
fine-tuned on whole articles (up to 2,048 tokens) from the Article-Bias-Prediction set,
tested on outlets it never saw. Not trained yet; the app does not use it.

## Layout

- `factsfirst/`: FastAPI server. `engines.py` (local classifiers), `highlight.py` (SHAP
  loaded words), `rewrite.py` (Claude), `jev.py` (Jev), `server.py` (all routes, and the app at
  `/app`), `biases.py` (bias types Claude tags and Jev judges by), `marks.py` (what the page
  marks, the 1 to 5 rating), `coverage.py` (other outlets on the same story, claim comparison,
  the sourced brief), `lean.py` (lean from text), `feeds.py` (RSS pull, story grouping, outlet
  positions), `history.py` (the articles the reader read, a local file), `swap.py` (name-swap
  and flip tests), `photo.py` (lead photo), `outlets.json` (outlet table with feeds),
  `baseline.py` and `leancheck.py` (evaluation).
- `extension/`: MV3 extension and the app. Side panel (`src/App.jsx`) and app
  (`src/DefactoApp.jsx`, `src/LeanChart.jsx`, `src/LeanChart3D.jsx`) in React + Astryx; content script, on-page UI,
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

# extension and app (one build; the server serves the app from extension/dist)
cd extension && npm install && npm run build

# stories and the outlet chart: pull every feed, group stories, estimate the lean of each
# outlet's newest articles (about 300 Claude calls the first time; cached by URL after that)
uv run --env-file .env python -m factsfirst.feeds --per-outlet 8
```

The app is at `http://localhost:8000/app`; in Chrome, "Install page as app" gives it its own
window. The reader's history, the feed and the lean cache live in `~/.defacto`
(`DEFACTO_DATA` to move it) and are never sent anywhere.

In Chrome: `chrome://extensions`, Developer mode on, "Load unpacked", pick `extension/dist`.
Open an article, click the defacto icon. Right-click selected text, "Analyze selection",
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
uv run --env-file .env python -m factsfirst.leancheck --n 300                         # lean vs Baly et al.
```

## Limits

- Ad blockers: the content script reads the page's own DOM, so blocked ads don't matter.
  Pages that render no article text (paywall stubs, PDFs, chrome:// pages) get the
  "no article" state with the selection and paste fallbacks.
- Neutral wording swaps only words that sit inside one text node; a loaded word split by
  markup stays highlighted but unchanged.
- Lean: an estimate from one article's text. Straight reporting from a partisan outlet reads
  as "no clear lean", by design. An outlet's dot rests on a handful of recent articles, and
  outlets with fewer than three scored articles are not plotted.
- The reader's dot covers every article they open at an outlet in `outlets.json` while the extension is installed (one Claude call each, once per article), plus links pasted into the app. Switch it off under Chart, "Add every news article I open".
- Paywalled outlets (NYT, WaPo, WSJ, Politico) appear in stories but their articles often
  cannot be read, so they are missing from briefs and from the chart.
- Feed terms: several outlets allow personal, non-commercial use only. Fine for a local demo;
  a product would need licences.
- Name-swap and flip lines appear only when hiding names or swapping the group moves the
  local model's score by 0.2 or more.
- X: text posts only, accuracy unmeasured.
- Labels are about wording, not truth: claims are "as stated in the article, not checked".
