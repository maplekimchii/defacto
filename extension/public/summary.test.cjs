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
