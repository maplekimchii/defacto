const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

// textmap.js is a classic content script; load it the way Chrome does, then read its exports.
const mod = { exports: {} };
new Function("module", fs.readFileSync(path.join(__dirname, "textmap.js"), "utf8"))(mod);
const textmap = mod.exports;
const { locate, locateSpan } = textmap;

test("finds a sentence split across nodes", () => {
  const chunks = ["Intro. The senator ", "slammed", " the bill. Outro."];
  assert.deepStrictEqual(locate(chunks, "The senator slammed the bill."), { start: [0, 7], end: [2, 10] });
});

test("tolerates nbsp and curly quotes", () => {
  const chunks = ["He said “no” again."];
  assert.ok(locate(chunks, 'He said "no" again.'));
});

test("tolerates line breaks and doubled spaces inside the page text", () => {
  assert.deepStrictEqual(locate(["A  long\n sentence here."], "A long sentence here."), { start: [0, 0], end: [0, 23] });
});

test("returns null when absent", () => {
  assert.strictEqual(locate(["Nothing here."], "Missing sentence."), null);
});

test("locates a word inside a split sentence", () => {
  const chunks = ["The senator ", "slammed", " the bill."];
  assert.deepStrictEqual(locateSpan(chunks, "The senator slammed the bill.", 12, 19), { start: [1, 0], end: [1, 7] });
});

test("an index built once answers many lookups", () => {
  const chunks = ["The senator ", "slammed", " the bill. It passed."];
  const idx = textmap.indexed(chunks);
  assert.deepStrictEqual(idx.locate("It passed."), textmap.locate(chunks, "It passed."));
  assert.deepStrictEqual(idx.locateSpan("The senator slammed the bill.", 12, 19), { start: [1, 0], end: [1, 7] });
});
