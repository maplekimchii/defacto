# defacto v1 design

> **Changed on 2026-12-09** after the check-in with Tovi and Dan
> (`docs/plans/2026-12-08-defacto-dailycheckinfeedback.md`), by Sean's decision: articles are
> now labelled left, centre or right (from their text, outlet names hidden); there is an app
> (`/app`) with a story feed, sourced briefs and an outlet chart with the reader's dot; ratings
> and reading history are kept by the local server, not in `chrome.storage.local`. The
> non-goals and anti-goals below that say otherwise no longer hold. `README.md` describes what
> is built.

Written 2026-12-08. Showcase: Monday 2026-12-14. Builds on the working v0 (`2026-12-07-facts-first-design.md`).
Inputs: `docs/plans/2026-12-08-defacto-v0feedback.md` (feedback from Tovi, Dan and guests) and
`docs/plans/2026-12-08-defacto-options.md` (measurements, options, two outside resources).

## Intent

v0 marks loaded words and shows results in a side panel. The feedback said three things: the
panel splits the reader's attention; most real bias is outside word choice (what is left out,
which photo, which identity details, the reader's own lens); and the tool should be honest about
what it cannot know. Our own measurement added a fourth: on word choice, Jev and Claude tie our
trained model with no training, so word-level detection is not what makes defacto different.

v1 moves the reading experience onto the page itself and adds the kinds of bias a sentence
model cannot see. Sean chose to mark the original article (not show a rewritten one first), and
then chose to build every direction, not a subset.

## Goals

1. The reader gets everything on the article page, without a side panel.
2. Show what this article does not say, by comparing it with other outlets on the same story.
3. Treat the lead photo as a choice, and show it next to other outlets' choices.
4. Give the reader a moment of self-reflection: their own rating against defacto's.
5. Show how the detector reacts when names or groups are swapped.
6. Work on X posts well enough to demo.
7. The product is called **defacto** everywhere a person sees a name.

## Non-goals

- A standalone app or a "paste a link" page.
- A rewritten article shown in place of the original.
- Left- or right-slanted rewrites. Real articles from other outlets replace the slider idea.
- More training of the local model.
- Threads. X only.
- A population-level map of readers' political views.

## Anti-goals (a failure even if it works)

- Text changed on the page with no visible mark, or with no one-click way back.
- A quote reworded, or counted as the outlet's bias.
- A generated or edited image. defacto never alters a photo's pixels beyond blur.
- "This article is N% biased" as the headline result of the cross-outlet comparison.
- An article labelled left or right because of its outlet. The outlet table only picks and labels the comparison columns ("left-leaning outlet").
- "More conservative than average": there is no average to compare with.
- The reader's ratings or reading history leaving their machine.
- One failed feature breaking another. Each piece below fails on its own and says so.

## Constraints

- Five days. Sunday is rehearsal and fixes only.
- Keys: `OPENROUTER_API_KEY` (Claude, `claude-opus-5-5`, Anthropic message format) and `TYPESAFE_API_KEY` (Jev) in `.env`.
- Server stays local (`localhost:8000`, FastAPI, uv). Extension stays Chrome MV3, React + Astryx for any panel UI. On-page UI is plain DOM inside a shadow root, so site styles cannot break it and it cannot break the site.
- Existing behaviour that stays: article-only extraction, per-tab results until re-run, quote handling, exact restore of swapped words, graceful loss of Claude or Jev.

## Approaches

Considered for the reading surface:
- **A. Mark the original (chosen by Sean).** Inline marks with hover cards. Cheapest, keeps the journalism intact, and DIY-MOD's users tied trust to visible marks and click-through.
- B. Neutral version first. A rewrite is a new source of bias and a new surface. Rejected.

Considered for scope: inline marks plus cross-outlet comparison; a thin slice of everything; inline marks only. **Sean chose all of it.** The design keeps that workable with a build order and a cut line (below): pieces are independent, and anything unfinished by Saturday night is switched off, not half-shown.

Considered for "the other side": Claude rewrites in three slants, or real articles. **Real articles (Sean's proposal).** It shows omission, and defacto never writes slanted text.

## The pieces

### 1. On-page reading (replaces the panel as the default)

- **Chip.** A small fixed element, bottom right, in a shadow root. States: "Analyze" → "Analyzing…" → a summary ("7 loaded · 2 quotes · 3 not in this article"). Click opens a drawer on the page with the neutral headline, claims, sourcing note and the pieces below. The extension icon toggles the chip. The side panel remains, opened from the drawer, for the full sentence list.
- **Marks.** A mark is either a loaded word found by the local model (as in v0) or a span of words Claude tied to a bias type. Both kinds are marked, and a word in both gets one mark whose card shows both. Claude's spans are marked in every sentence, including those the local model scored below 0.5. Quoted ones stay grey. (My call: without Claude's spans, identity details and attributions would have no mark to hang a card on.)
- **Counts.** A sentence is "flagged" when the local model scores it 0.5 or more, or Claude tags a span in it. The chip's "loaded" number is the count of marks outside quotes. The 1–5 rating (piece 6) uses the same definition, so the number agrees with what the reader sees on the page.
- **Hover card** on a mark: the original word; the bias type label and the exact words Claude tied to it; the neutral word if there is one; "Use neutral word" / "Show original" for that one word; the name-swap line when present (piece 5).
- **Swapped words** carry a dotted underline and a "changed by defacto" line in the card. One click restores one word; the drawer restores all.
- **Fix from the first live run:** a neutral replacement must be a rewording of the same word. The server drops a replacement equal to the original, and the prompt says to delete a loaded modifier (return an empty replacement) instead of inventing a new one. An empty replacement removes the word and its following space, with the same mark and restore.
- **Facts first** (blur until "Show the article") stays, toggled from the drawer.

### 2. More kinds of wording bias

- New bias type `identity_detail` in `factsfirst/biases.py`: a race, gender, religion, nationality or similar descriptor the story does not need ("black teenager kills", "female officer fails"). Claude tags it; the card says "This detail may not be needed for the story". No replacement is offered automatically.
- **Observed or claimed.** For a charged description of an event ("aggressively shoved"), Claude returns who it is attributed to, or that it is attributed to no one. The card shows "Described by: the writer (no source given)" or the source. defacto does not reword it. This is a new field on a bias item, not a new type.

### 3. Other coverage (same story, other outlets)

Flow, started automatically after the main analysis and shown when ready:
1. Server builds a search query from the neutral headline and the main names.
2. Server searches news and keeps candidates from the last 7 days.
3. Server picks up to one left-leaning, one centre and one right-leaning outlet, different from the current one, using `factsfirst/outlets.json` (a hand-entered table of about 40 large US outlets: domain, name, lean).
4. Server fetches each article and extracts its text.
5. One Claude call checks that each candidate is the same event (drops those that are not), extracts each article's claims, and groups all claims: **in all**, **only in this article**, **not in this article** (with which outlet reported it).
6. The drawer shows the three groups, each claim linked to its source article. Wording is "not in this article", never "omitted".

- **Manual path, always present:** a box in the drawer to paste another article's URL and compare with it. It is the fallback if search fails, and the safe path for the demo.
- **Unknowns the builder must test first (Thursday morning):** which search source gives usable article URLs. Google News RSS returns good matches (38 results for a test query) but its links are redirects that need resolving; Bing News RSS and GDELT are the alternatives (GDELT returned no JSON in one test). If none works in two hours, ship the manual path and a small list of prepared demo pairs.
- Paywalled or unreadable candidates are skipped. Fewer than one usable candidate: the section says "No other coverage found" and offers the paste box.

### 4. The photo

- The content script finds the lead image (the article's first large image or `og:image`) with its caption and alt text.
- **Why this photo?** The server sends the image and caption to Claude, which returns how the subject is shown (expression, angle, crop, setting), a tag (flattering / unflattering / neutral) and a one-sentence reason. A badge on the image opens a card with this. If the photo shows no person, or Claude is unsure, there is no badge.
- **Other outlets' photos.** When piece 3 has articles, their lead images appear in a strip in the same card, each labelled with its outlet. Images are shown by URL from their own sites, not copied.
- No replacement and no editing. Facts first may blur the photo, as today.

### 5. Name-swap and flip tests

- The main Claude call also returns the people, organisations and countries named in each flagged sentence, and for a flagged sentence about a social group, the same sentence with the group swapped ("women" → "men").
- The server replaces names with Person1, Org1, Country1 and scores the result with the local model. Same for the flipped sentence.
- The hover card shows the change when it is 0.2 or more: "With names hidden, the score falls from 0.91 to 0.38: the names drive this more than the wording." Smaller changes are not shown.
- This is a demonstration of how the detector behaves. It does not change the sentence's label.

### 6. The reader's rating

- After analysis and before marks appear, the chip asks: "How biased is this article?" with a 1–5 control and "Skip". Then marks appear, with "You: 2 · defacto: 4".
- defacto's 1–5 comes from the share of the writer's own sentences that are flagged (quotes excluded); the builder sets the cut points and shows them in the card.
- Ratings are kept in `chrome.storage.local`: URL, outlet domain, outlet lean from the table, both ratings, date.
- After three or more rated articles, the drawer shows the pattern in plain words, for example: "On left-leaning outlets you rate articles 1.3 points less biased than defacto does; on right-leaning outlets, 0.2 more." A "Delete my ratings" button clears it.
- A setting turns the question off.

### 7. X posts

- Nothing is sent from X until the reader presses "Scan posts" on the chip. The chip then shows "Scanning posts" with a stop control, and scanning ends when the tab closes. (My call: an article is only sent after a click, and posts should be no different.)
- While scanning on `x.com`, the content script watches for posts entering the view, sends their text in batches to a new server route, and marks loaded phrases in the post text with the same marks and hover card.
- Scoring is by Claude (the `detect` function already built for the baseline), since posts are not news sentences. Results are cached by post text.
- Demo grade: text posts only, English only, no images, no quote-post nesting. Accuracy on posts is unmeasured and the card on X says "experimental".

### 8. Name

- "defacto" in the extension name, icon title, chip, drawer, panel, README and docs.
- The Python package stays `factsfirst` (my call: a rename touches every import and buys nothing a person sees).

## Server shape

- `/analyze` keeps its contract and gains optional fields: `identity_detail` items and `attributed_to` in `bias`; `swap` per sentence (`{names: {from, to}, flip: {from, to}}` when present); `rating` (1–5).
- New routes: `POST /coverage` (title, text or claims, url; or two URLs for the manual path), `POST /photo` (image URL, caption, alt, article title), `POST /posts` (list of texts).
- Each new route fails alone: the extension shows that section as unavailable and everything else stays.
- Article text for other outlets is extracted on the server. A library for that is the builder's choice.

## Build order and cut line

| Day | Pieces |
|---|---|
| Wed | 8 (name), 1 (chip, drawer, hover card, swap fix). Demo articles chosen (see below). |
| Thu | 3: search test first, then coverage end to end, manual path included |
| Fri | 3 finished; 2 and 5 (same Claude call, same card) |
| Sat | 4 (photo), 6 (rating), 7 (X) in that order |
| Sun | Three demo articles, rehearsal, fixes. No new features. |

Cut line: at the end of Saturday, any piece that does not work on all three demo articles is switched off in the build. Order of sacrifice if time runs short: 7, then 6, then the "why this photo" label (the photo strip stays if 3 works).

## Demo articles

Three articles are the acceptance test for every piece and for the cut line. They are chosen on Wednesday, not Sunday. Each needs: a lead photo of a person, coverage of the same event by at least one left-leaning and one right-leaning outlet in the table, and at least one quote. Saved copies are kept so the demo does not depend on a live page. Who picks them and which topics to avoid: open, Sean to answer.

## Checks

- Every server function with logic gets a pytest test; pure page functions get a Node test, as in v0.
- Before Sunday: the three demo articles run end to end in real Chrome, each piece seen working, on a fresh profile.
- v0's known gaps that matter more inline (first-occurrence matching of repeated words, capitalisation of a replacement at a sentence start) are fixed in piece 1.

## Left to the builder

- The search source and URL resolution (after the Thursday test).
- The article-text library on the server.
- Visual design of chip, drawer and cards, within Astryx's gothic theme colours.
- Cut points for the 1–5 rating.
- How many posts per batch on X and how to find post text in X's page.
- Contents of `outlets.json` (source the leanings from a published rating and name it in the file).
