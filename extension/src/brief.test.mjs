import assert from "node:assert";
import test from "node:test";
import { leanWords } from "./brief.js";

test("puts a lean estimate in words", () => {
  assert.equal(leanWords({ label: "left" }), "leans left");
  assert.equal(leanWords({ label: "centre" }), "no clear lean");
});

import { placeLabels, plottable } from "./brief.js";

test("a label goes right of its dot, or on another side when that would cover an earlier label", () => {
  const got = placeLabels([{ x: 100, y: 100, text: "Fox News" }, { x: 104, y: 103, text: "Daily Mail" }, { x: 400, y: 100, text: "BBC" }]);
  assert.deepEqual(got.map((l) => l.anchor), ["start", "end", "start"]);
  assert.deepEqual([got[1].x, got[1].y], [92, 107]);
});

test("a label with no free side is left out (the dot's tooltip still names it)", () => {
  const crowd = [0, 1, 2, 3, 4, 5].map(() => ({ x: 100, y: 100, text: "Same spot" }));
  assert.equal(placeLabels(crowd).filter(Boolean).length, 4);
});

test("only outlets with both axes and at least three scored articles are plotted", () => {
  const dots = [{ outlet: "A", economic: 0, social: 1, scored: 3 }, { outlet: "B", economic: null, social: 1, scored: 5 }, { outlet: "C", economic: 0, social: 0, scored: 2 }];
  assert.deepEqual(plottable(dots).map((d) => d.outlet), ["A"]);
});

import { ratingPattern } from "./brief.js";

test("says how the reader's ratings differ from defacto's, by the lean of the article", () => {
  const five = (label, yours) => Array.from({ length: 5 }, () => ({ label, yours, defacto: 3 }));
  const arts = [...five("left", 1), ...five("right", 4), { label: "left", yours: 2, defacto: 3 }, { label: "centre", yours: 3, defacto: 3 }, { label: "right", yours: null, defacto: null }];
  assert.deepEqual(ratingPattern(arts), [
    "On the 6 articles you rated that lean left, you rate them 1.8 points less biased than defacto does.",
    "On the 5 articles you rated that lean right, you rate them 1.0 points more biased than defacto does.",
  ]);
});

test("says nothing for a lean with fewer than five rated articles, or no gap", () => {
  const four = Array.from({ length: 4 }, () => ({ label: "left", yours: 1, defacto: 3 }));
  assert.deepEqual(ratingPattern(four), []);
  assert.deepEqual(ratingPattern(Array.from({ length: 6 }, () => ({ label: "left", yours: 3, defacto: 3 }))), []);
});

import { paragraphs, segments } from "./brief.js";

test("paragraphs groups a brief's sentences by their paragraph number", () => {
  const s = [{ text: "a", para: 0 }, { text: "b", para: 0 }, { text: "c", para: 1 }, { text: "d" }];
  assert.deepEqual(paragraphs(s).map((p) => p.map((x) => x.text)), [["a", "b", "d"], ["c"]]);
});

test("segments cuts a sentence into plain and marked pieces, skipping overlaps", () => {
  const marks = [{ start: 2, end: 10, why: "x" }, { start: 8, end: 12 }, { start: 13, end: 15 }];
  assert.deepEqual(segments("A reckless claim.", marks).map((p) => [p.text, !!p.mark]),
    [["A ", false], ["reckless", true], [" cl", false], ["ai", true], ["m.", false]]);
  assert.deepEqual(segments("Plain.", []), [{ text: "Plain.", mark: null }]);
});

import { spread } from "./brief.js";

test("spread pushes dots that share a spot apart and leaves distant dots where they are", () => {
  const got = spread([{ x: 100, y: 100 }, { x: 100, y: 100 }, { x: 103, y: 100 }, { x: 400, y: 300 }], 14);
  const d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  assert.ok(d(got[0], got[1]) >= 13.9 && d(got[0], got[2]) >= 13.9 && d(got[1], got[2]) >= 13.9);
  assert.deepEqual(got[3], { x: 400, y: 300 });
  assert.ok(got.slice(0, 3).every((p) => d(p, { x: 101, y: 100 }) < 20));
});

test("a label never sits on another dot when dots have a radius", () => {
  const got = placeLabels([{ x: 100, y: 100, text: "Fox News" }, { x: 130, y: 100, text: "BBC" }], 13, 5.8, 7);
  assert.equal(got[0].anchor, "end");
});

import { nextStory, shares, steer, storyKey } from "./brief.js";

test("shares turns left, centre and right counts into whole percentages", () => {
  assert.deepEqual(shares({ left: 3, centre: 0, right: 1 }), { left: 75, centre: 0, right: 25, n: 4 });
  assert.deepEqual(shares({ left: 0, centre: 0, right: 0 }), { left: 0, centre: 0, right: 0, n: 0 });
});

test("nextStory is the first unread story after the open one, wrapping around, never the open one", () => {
  const stories = [{ urls: ["a"] }, { urls: ["b"] }, { urls: ["c"] }];
  assert.equal(nextStory(stories, storyKey(["a"]), new Set([storyKey(["b"])])), stories[2]);
  assert.equal(nextStory(stories, storyKey(["c"]), new Set()), stories[0]);
  assert.equal(nextStory(stories, storyKey(["a"]), new Set([storyKey(["b"]), storyKey(["c"])])), stories[1]);
  assert.equal(nextStory([stories[0]], storyKey(["a"]), new Set()), null);
});

test("steer says which way a feed tilts against what the outlets published, or nothing under 20 headlines", () => {
  const published = { left: 40, centre: 20, right: 40 };
  assert.equal(steer({ surface: "news.google.com", n: 20, split: { left: 15, centre: 2, right: 3 } }, published),
    "75% of the 20 news headlines this feed showed you came from left-rated outlets. Those outlets published 40% of the headlines of the outlets defacto follows.");
  assert.equal(steer({ surface: "x.com", n: 20, split: { left: 8, centre: 4, right: 8 } }, published), "This feed's mix is close to what the outlets published.");
  assert.equal(steer({ surface: "x.com", n: 19, split: { left: 19, centre: 0, right: 0 } }, published), null);
});

import { blindSpot, layers, phraseMarks, sourceMix, tint } from "./brief.js";

test("sourceMix says which side reported a sentence and names an outlet that reported it alone", () => {
  const articles = [{ outlet: "CNN", lean: "left" }, { outlet: "Fox News", lean: "right" }, { outlet: "Reuters", lean: "centre" }, { outlet: "Blog", lean: null }];
  assert.deepEqual(sourceMix([0, 1, 2], articles), { lean: 0, only: null });
  assert.deepEqual(sourceMix([0, 2], articles), { lean: -0.5, only: null });
  assert.deepEqual(sourceMix([1], articles), { lean: 1, only: "Fox News" });
  assert.deepEqual(sourceMix([0], [articles[0]]), { lean: -1, only: null }); // a brief from one article has no "only"
});

test("tint is blue for left, red for right, stronger further out, and nothing near the middle", () => {
  assert.equal(tint(0.2), "transparent");
  assert.match(tint(-1), /blue\) 35%/);
  assert.match(tint(0.5), /red\) 23%/);
});

test("phraseMarks finds each phrase that is in the text", () => {
  assert.deepEqual(phraseMarks("The regime did it, critics admit.", ["admit", "regime", "absent"]), [{ start: 27, end: 32 }, { start: 4, end: 10 }]);
});

test("plottable can ask for other axes", () => {
  const dots = [{ outlet: "A", tilt: 1, loaded: 0.1, scored: 3 }, { outlet: "B", tilt: 1, loaded: null, scored: 5 }];
  assert.deepEqual(plottable(dots, "tilt", "loaded").map((d) => d.outlet), ["A"]);
});

test("a label that would run past the chart's edge goes on another side", () => {
  assert.equal(placeLabels([{ x: 95, y: 50, text: "wide label" }], 13, 5.8, 0, 100)[0].anchor, "end");
});

test("layers flags reworded and added pieces, and a loaded phrase inside an added passage", () => {
  assert.deepEqual(layers("The regime did A, as the regime did in 2019.", ["regime"], ["as the regime did in 2019", "absent"]), [
    { text: "The ", loaded: false, added: false },
    { text: "regime", loaded: true, added: false },
    { text: " did A, ", loaded: false, added: false },
    { text: "as the regime did in 2019", loaded: false, added: true },
    { text: ".", loaded: false, added: false },
  ]);
  assert.deepEqual(layers("An awful move, critics say.", ["awful"], ["An awful move"]).map((p) => [p.text, p.loaded, p.added]), [["An ", false, true], ["awful", true, true], [" move", false, true], [", critics say.", false, false]]);
});

test("blindSpot names the side that is missing from a story the other side covers", () => {
  assert.equal(blindSpot({ left: 6, centre: 1, right: 0 }), "right");
  assert.equal(blindSpot({ left: 0, centre: 0, right: 2 }), "left");
  assert.equal(blindSpot({ left: 1, centre: 3, right: 0 }), null);
  assert.equal(blindSpot({ left: 3, centre: 0, right: 1 }), null);
});

test("a slanted version shows that side's photo, the neutral one a photo from each side", async () => {
  const { photos } = await import("./brief.js");
  const articles = [{ outlet: "A", lean: "right", image: "r.jpg" }, { outlet: "B", lean: "left", image: "l.jpg" }, { outlet: "C", lean: "left", image: "l2.jpg" }, { outlet: "D", lean: "centre" }];
  assert.deepEqual(photos(articles, -2).map((a) => a.outlet), ["B"]);
  assert.deepEqual(photos(articles, 1).map((a) => a.outlet), ["A"]);
  assert.deepEqual(photos(articles, 0).map((a) => a.outlet), ["B", "A"]);
  assert.deepEqual(photos([{ outlet: "A", lean: "right", image: "r.jpg" }], -1).map((a) => a.outlet), ["A"]); // no left photo: any photo
  assert.deepEqual(photos([{ outlet: "D", lean: "centre" }], 0), []);
});
