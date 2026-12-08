# defacto: options after the v0 feedback

Discussion material, written 2026-12-08. Nothing here is built yet except where it says so.
Feedback it answers: `2026-12-08-defacto-v0feedback.md`. Showcase: Monday 2026-12-14.

## 1. What we measured today

All on the same 312 BABE test sentences (biased or not, macro F1).

| Engine | Training on BABE | Plain definition | With bias-type list |
|---|---|---|---|
| Our DeBERTa model | yes | 0.857 | n/a |
| Jev (`jev-1.13.0`) | none | 0.873 | 0.860 |
| Claude (`claude-opus-5-5`, via OpenRouter) | none | 0.851 | 0.858 |

Full table: `RESULTS.md`.

- With 312 sentences, a gap under about 0.04 is noise. **The three engines tie.**
- The bias-type list does not change the score either way (Jev −0.013, Claude +0.007). It is still useful for the label shown to the reader.
- Opinion labels (factual / mixed / opinion): our model 0.757, Jev 0.68. Ours is ahead there.
- Earlier result: on an outlet left out of training, our model drops from 0.87 to 0.80. Jev and Claude have not been tested on that split. BABE is public, so either may have seen it in training.

Result files: `results/baseline_{jev,claude}_{plain,types}_*.json`.

## 2. What a sentence classifier cannot see

Most of the feedback is about bias that no sentence-level model detects, ours or anyone's:

| Feedback point | Sentence model sees it? |
|---|---|
| Loaded words ("slammed") | yes |
| Irrelevant identity detail ("black teenager kills") | no: the words are neutral one by one |
| What the article leaves out | no |
| Which photo was chosen | no |
| "Aggressively shoved": observed or the writer's view? | no: needs the source of the claim |
| The reader's own lens | no |

So the question "is our model the best choice?" has a short answer: for loaded words, any of the three will do, and that part is no longer where the project stands out.

## 3. Directions

### A. Inline marks (chosen)
Loaded words are marked on the page. Hovering a mark shows the original word, the bias type and the reason, like a grammar checker. The side panel becomes optional.
- Exists already: highlights, in-place neutral wording, exact restore.
- To build: hover card, a small on-page summary chip in place of the panel. About 1 day.

### B. Same story, other outlets (replaces the left/right slider)
Sean's proposal: gather real articles on the same event from left- and right-leaning outlets, not rewrites.

How it would work:
1. Build a search query from the neutral headline and the main names in the article.
2. Search news (candidates: Google News RSS, GDELT; both free, neither tested by us yet).
3. Keep one or two results from each side, using a fixed table of outlet leanings (AllSides publishes one; check its licence).
4. Fetch each article and extract its factual claims with the Claude call we already have.
5. Match claims across the articles. Show three groups: **reported by all**, **only in left-leaning coverage**, **only in right-leaning coverage**.

Why it matters: it is the only item here that shows *omission*, the bias a sentence model cannot see. It also avoids generating slanted text.

Risks: matching the same event (not just the same topic); paywalls; an outlet's leaning is not the leaning of one article; with one article per side, "only the left reported it" is a weak claim. About 2 days.

### C. Who should detect loaded words
| Option | For | Against |
|---|---|---|
| Keep ours first, Claude for reasons (today) | free, instant, works offline; best on opinion labels | no better than zero-shot models on bias; leans on outlet style |
| Jev or Claude only | same accuracy with no training; gives reasons and types | cost and delay per article; needs a network |
| Stop scoring sentences; do B only | the most distinctive product | drops the part that already works |

Extra tests that work with any engine (the team already has something like the first):
- **Name swap:** replace people and countries with Person1, Country1 and score again. A drop means the names drove the score.
- **Flip test:** swap the group ("women" to "men") and compare scores.
- **Identity detail:** a seventh bias type for descriptors the story does not need.
- **Observed or claimed:** for a charged description, show who it is attributed to, or that it is attributed to no one. Do not reword it.

### D. Images
- **Label (about 1 day):** send the lead image and its caption to Claude. It describes how the subject is shown (expression, angle, crop, setting) and tags the image flattering, unflattering or neutral, with the reason. A badge sits on the image.
- **Compare (cheap once B exists):** show the lead images other outlets chose for the same event, side by side.
- **Replace:** not recommended. Generating a new image of a real politician is a fabricated photo. Swapping in another outlet's photo is possible for a demo, but it is their copyrighted image.
- Section 6 covers what the DIY-MOD paper does with images.

### E. Reader score
- **Version that can be true on Monday:** before the marks appear, the reader rates the article's bias on a slider. Then they see the model's rating. After several articles, across outlets of known leaning, the extension shows a pattern: "you rate left-leaning outlets as less biased than the model does". Stored on the reader's machine only. About 1 day; needs the outlet table from B.
- **"More conservative than average":** needs an average. We have no users. One possible source: BABE's parent dataset (MBIC) is reported to include each annotator's political leaning; if so, a ten-sentence quiz could compare the reader to those annotators. To verify before promising it.
- **Research map of political views:** needs many users and consent. Political opinion is sensitive personal data. A pitch slide, not a Monday feature.

### F. X and Threads
A content script marks posts in the feed. Posts are short and informal, and our model was trained on news sentences, so Claude or Jev would do the scoring. Accuracy on posts is unmeasured. The pages change often and resist scripts. About 1 day for a demo on X only.

## 4. Suggested order for Monday

| Day | Work |
|---|---|
| Wed | A: hover cards and on-page chip |
| Thu–Fri | B: other outlets and the three claim groups |
| Sat | D label and compare, or E slider (pick one) |
| Sun | Three demo articles, rehearsal, fixes |

F and the name-swap work wait on the team discussion.

## 5. Questions for the team

1. What does the team's name-swap tool do, and can defacto call it?
2. Keep our model as the first pass, or switch loaded-word detection to Jev? The scores do not decide it.
3. Saturday: images or the reader slider?
4. "Biased compared with what?" Peer outlets on the same story (direction B), or a fixed standard?

## 6. What the two resources say

### DIY-MOD (Rashed and Jahanbakhsh, CHI 2026; pages 1–12 of 22 read)
A browser extension that changes posts in a Reddit feed to fit one user's stated sensitivities, without hiding the post. Code: https://github.com/UMichHCI/diymod

How it changes page content:
- A per-site adapter intercepts the network responses that carry new posts, before the page renders them. It pulls out the text and image URLs and sends them to a server.
- The server checks each post against the user's filters with a vision-language model, picks a change, and returns instructions.
- Light changes (blur, cover, warning overlay, reworded text) are applied in the browser with CSS. Heavy changes (remove an object from a photo, replace it, redraw it in a painted style) are generated on the server and the new image is served back.
- Every changed item carries a "Modified by DIY-MOD" badge, and the user can click through to the original.
- Cost: one batch of 25 posts took 50 to 250 model calls and 5 to 15 seconds. They cache and prefetch to keep up with scrolling.

What we can use:
- **The badge and click-through.** Their participants tied trust to it. Our marks should always show that defacto changed something and give the original back in one click.
- **Blur and overlay on images are cheap** (CSS only). A "why this photo?" overlay on a lead image fits direction D without generating anything.
- **Intercepting responses is for feeds.** A news article is already on the page, so our current approach (edit the page after load) is the right one. Interception matters only for X and Threads (direction F).
- **A caution from their study:** some users feared building their own bubble. The same worry applies to showing readers only neutralized text. It supports marking the original over replacing it.
- Their image edits serve one person's comfort. Editing a news photo to look "neutral" changes evidence. This does not change the advice against replacement in D.

### Dan's Perplexity chat (best methods for detecting bias, including what gets covered)
- Research separates three kinds of bias: which stories run (selection), how visible an issue is (coverage), and how slanted the wording is (statement). **Sentence classifiers only address the third.** That matches section 2.
- Selection cannot be seen in one article. It needs a comparison: other outlets, the same outlet over time, or real-world event counts. The arXiv paper in the feedback doc (Bourgeois et al., 2018) is one such method, using GDELT event data.
- The closest thing to state of the art is the Media Bias Detector (Science Advances, 2026): LLM labels for topic, lean, tone and focus per article and sentence, checked daily by people. It gives **no bias score**. It compares publishers on the same story.
- Cautions: fixed left/right outlet ratings miss variation by topic and by article; and not covering a story can be a fair news judgement, so a gap is not proof of bias.

What this means for us:
- It supports direction B, and the comparison as the product: "here is what each outlet reported", not "this article is 62% biased".
- It weakens anything built on a fixed outlet-leaning table (B step 3, and the reader score in E). Use the table to pick which outlets to compare, not to label an article.
- Wording for B should be "not in this article", not "omitted".

## 7. First live run of Claude (2026-12-08)

One five-sentence test article through the running server, Claude via OpenRouter:
- Worked: neutral headline, four claims with sources, bias types with the exact words, a sourcing note, and the quoted sentence left alone.
- Wrong: "reckless council" became "city council" (a new word, not a neutral one), and "budget" was "replaced" with "budget". The replacement step needs a rule: drop a loaded modifier, and skip no-op swaps. This matters more once marks are inline (direction A).
