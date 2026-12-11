const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const mod = { exports: {} };
new Function("module", fs.readFileSync(path.join(__dirname, "summary.js"), "utf8"))(mod);
const { chip } = mod.exports;

const s = (quoted, marks) => ({ quoted, marks });

test("counts marks outside quotes as loaded and mostly-quoted sentences as quotes", () => {
  const result = { sentences: [s(0, [{ quoted: false }, { quoted: false }]), s(0.8, [{ quoted: true }]), s(0.2, [])] };
  assert.equal(chip(result), "2 loaded · 1 quote");
});

test("says so when nothing is marked", () => {
  assert.equal(chip({ sentences: [s(0, [])] }), "No loaded wording found");
});

test("adds what other coverage reported that this article did not", () => {
  const result = { sentences: [s(0, [{ quoted: false }]), s(0.9, []), s(0.7, [])] };
  assert.equal(chip(result, { not_here: [1, 2, 3] }), "1 loaded · 2 quotes · 3 not in this article");
  assert.equal(chip(result, { not_here: [] }), "1 loaded · 2 quotes");
});

const { addLeanMarks } = mod.exports;

test("names the lean in the chip and does not count lean evidence as loaded", () => {
  const result = { sentences: [s(0, [{ quoted: false }, { quoted: false, types: [{ type: "lean" }] }])] };
  assert.equal(chip(result, null, { label: "left" }), "1 loaded · leans left");
  assert.equal(chip(result, null, { label: "centre" }), "1 loaded · no clear lean");
  assert.equal(chip(result, null, { message: "unavailable" }), "1 loaded");
});

test("turns lean evidence into marks on the sentence that holds the words, skipping words already marked", () => {
  const result = { sentences: [
    { text: "The tax cut would free job creators.", marks: [] },
    { text: "Critics slammed the radical plan.", marks: [{ start: 8, end: 15, text: "slammed" }] },
  ] };
  addLeanMarks(result, { evidence: [
    { axis: "economic", quote: "free job creators", why: "pro-business framing" },
    { axis: "social", quote: "slammed the radical", why: "overlaps a mark" },
    { axis: "social", quote: "not on the page", why: "x" },
  ] });
  assert.deepEqual(result.sentences[0].marks, [{
    start: 18, end: 35, text: "free job creators", source: "ai", neutral: null, quoted: false, attributed_to: null,
    types: [{ type: "lean", label: "Lean evidence (economic)", why: "pro-business framing" }],
  }]);
  assert.equal(result.sentences[1].marks.length, 1);
  addLeanMarks(result, { evidence: [{ axis: "economic", quote: "free job creators", why: "again" }] }); // a second run adds nothing
  assert.equal(result.sentences[0].marks.length, 1);
});
