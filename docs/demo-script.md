# defacto: demo script and Q&A notes

For the demo on 2026-12-14. The pitch deck comes first and makes the case that polarization is a problem. The demo then has one job: show that defacto lets a reader *feel* framing, then see their own.

Numbers in this file come from the running app and `README.md` on the day. Re-check any that you plan to say out loud.

## Before you start (5 minutes)

1. Open `http://localhost:8000/app`. If it does not load, start the server from the repo folder:
   `uv run --env-file .env uvicorn factsfirst.server:app --port 8000`
2. Check the OpenRouter balance at `https://openrouter.ai/settings/credits`. At 14:40 on the day the key had about $742 left, after out-of-credit errors that morning. With no credit, anything not already saved fails.
3. Prefer stories that are already written: they open at once. At the last check the first 14 stories in Today were ready, 13 of them with slider versions. "Vance urges business leaders" had no slider versions. An unwritten story works when there is credit, but it takes time to write, so do not open one live.
4. Click through the exact path below once. The feed pulls itself again every 30 minutes, so the order of stories can change between rehearsal and demo. Pick your story by its headline, not by its position.
5. Close other tabs and notifications. Make the browser text large enough to read from the back.

## The demo (about 4 minutes)

### 1. Which side wrote this? (45 seconds)

Today opens with the opening of an article, outlet hidden.

- Ask the room: left, centre or right? Take a show of hands, then click their answer.
- The card reveals the outlet and defacto's reading.
- Line to say: "You just did what defacto does. It reads lean from the text with the outlet's name removed."

If the first card is dull, press "Another" before you start. This control was not click-tested this week: try it in rehearsal.

### 2. One story, every outlet (45 seconds)

Open a story with coverage from both sides. Good candidate today: "Supreme Court declines to hear challenges to Texas and Louisiana Ten Commandments classroom laws" (10 outlets: 5 left, 5 right).

- Point at the rewrite: one neutral version built from every outlet, facts most outlets support first.
- Point at the outlet list: tap one to read its own article inside the app.
- Line to say: "Ten newsrooms, one page, and you can see who reported what."

### 3. The slider (60 seconds). This is the strongest moment.

Drag the five-step slider to Left, then to Right.

- The headline and text change at once. The photo changes too: at Neutral the page shows the photo each side's outlets chose, side by side; slid left or right it shows that side's photo.
- Shaded phrases are reworded. Underlined text was added. A list shows the neutral sentences that were left out.
- Line to say: "Same event. Framing is three moves: change the words, add background, leave facts out. Here you can see each one."

Say plainly that the added background comes from Claude's own knowledge and is not checked. Saying it first is stronger than being asked.

### 4. Blind spots (30 seconds)

Back on Today, open "Blind spots", or point at a badged story.

- Candidates today: "Texas Sen.-elect James Talarico says Holy Family would be detained by ICE" (4 right, 0 left) and "White House panel holds closed-door hearing on removing Fed Governor Lisa Cook" (3 left, 1 centre, 0 right).
- Line to say: "If you only read one side, you never saw this story at all."

### 5. The chart (45 seconds)

Open Chart.

- It opens in 3D: economic lean across, loaded wording up, social lean in depth. Each dot is an outlet, placed from its articles' text. Drag once to turn it, then point at one outlet.
- Click "Claude against our model": two independent readings of the same outlets, close to the diagonal.
- Open "Your reading": every article you opened is a dot in its own 3D chart, with your average. This is where your own dot now lives.

### 6. Close (15 seconds)

Your feeds, if time allows: what Google News and X put in front of you against what the outlets published. Then stop. End on the reader, not on the technology.

## If something breaks

| What you see | What to do |
|---|---|
| A story shows "being written" or an error | Go back, open one of the ready stories. |
| The feed says Claude cannot be reached | Keep going. Saved stories, the chart and the guess card still work. |
| The article meter says the lean is unavailable | Point at "Our model leans ...". It runs on the laptop and needs no credit. |
| The page hangs | Reload. Everything shown is saved locally. |
| The app is down | Restart the server with the command above. First load takes about 7 seconds. |

## Numbers you can say

- **Lean from text alone:** on 300 articles from outlets the published models never saw, Claude scores 57%. The paper's own trained models score 37 to 51% on that test (Baly et al. 2020). When Claude says left or right, it matches the label 94% of the time. Source: `RESULTS.md`.
- **Against AllSides, by outlet:** Claude puts 22 of 27 outlets on their rated side and none on the opposite side.
- **Our own model:** a second opinion that runs locally. 22 of 29 outlets on their rated side, 1 opposite, tested on outlets held out of its calibration. Only 59% of single articles match, so it reads outlets better than one article.

Do not say that defacto checks facts. It does not. It shows what outlets reported and how they worded it.

## Q&A: likely questions and honest answers

**"The model just knows Fox is right-wing."**
Outlet names are removed before the model reads the text, and it must quote the words it judged by. The 57% result is on outlets no trained model had seen.

**"Why trust one model's rewrite over seven newsrooms?"**
The rewrite adds nothing of its own: each sentence names the outlets that reported it, and every original article is one tap away. It is a way in, not a replacement.

**"The name says facto. Do you check facts?"**
No. The page says so: facts are as the outlets state them. The promise is seeing the framing, and what the outlets agree on.

**"The slider adds things. Isn't that making up news?"**
The slider is a demonstration of framing, labelled as such. Added text is underlined and marked as unchecked, and left-out sentences are listed. The neutral version stays one step away.

**"Who decides what is left and what is right?"**
Outlet ratings come from AllSides. Article lean is the model's estimate from wording. The two-axis view (economic, social) has no ground truth and is labelled an estimate.

**"How big is the sample?"**
Small. An outlet's dot rests on a handful of recent articles, and outlets with fewer than three are not drawn. Pointing at a dot shows its 95% range.

**"What about publishers' rights?"**
This is a local, non-commercial demo. Several outlets allow personal use only. A product would need licences, or would link out and show less text.

**"What leaves my computer?"**
Reading history, the feed and the scores stay in a local folder. Article text goes to Claude for the rewrite and the lean estimate. The two wording models and our direction model run on the laptop.

**"How is this different from Ground News or AllSides?"**
Those label the outlet. defacto reads the article's own text, lets you move the framing yourself with the slider, and shows what your feeds served you. Do not claim more than that: you have not compared products feature by feature.

**"What does it cost to run?"**
Each story costs several Claude calls (the rewrite plus four slider versions). Sorting tasks run on a much cheaper model. No per-story figure was measured: say so if asked.

**"Did you train your own model?"**
Partly. Two wording classifiers were trained earlier (newsChecker, on the BABE dataset). The direction model is a published classifier with two changes of ours: paragraph-by-paragraph reading with outlet names hidden, and a calibration layer. A model trained from scratch on whole articles is in progress and is not in the app. Its first results are not better than what the app uses.

**"Does it work outside US politics?"**
The outlets are American and Canadian and the axis is left to right. That is the starting point, not a claim about other countries.

**"What would make a reader come back?"**
Today's feed for the news itself, blind spots for what they missed, and their own dot moving on the chart as they read.

## Known weak spots (know them, do not volunteer them)

- Paywalled outlets (NYT, WaPo, WSJ, Politico) appear in stories but their text often cannot be read. The Hill and The Atlantic also block the app.
- Straight reporting from a partisan outlet reads as "no clear lean". That is by design.
- The direction model has no check that a text is political. A sports article still gets a lean.
- Some chart positions look surprising because samples are small.
- The X post scanner in the extension is experimental and unmeasured. Leave it out of the demo.
