const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const mod = { exports: {} };
new Function("module", fs.readFileSync(path.join(__dirname, "served.js"), "utf8"))(mod);
const { surfaceOf, outletOf, byName } = mod.exports;
const OUTLETS = [{ domain: "cnn.com", name: "CNN", lean: "left" }, { domain: "foxnews.com", name: "Fox News", lean: "right" }];

test("only sites that arrange a feed for the reader count as a surface", () => {
  assert.equal(surfaceOf("news.google.com"), "news.google.com");
  assert.equal(surfaceOf("www.reddit.com"), "reddit.com");
  assert.equal(surfaceOf("twitter.com"), "x.com");
  assert.equal(surfaceOf("www.cnn.com"), null);
});

test("a link's outlet comes from its address, or from a domain its card prints", () => {
  assert.equal(outletOf("https://edition.cnn.com/2026/a", "", OUTLETS).name, "CNN");
  assert.equal(outletOf("https://t.co/abc", "foxnews.com Senate passes the budget", OUTLETS).name, "Fox News");
  assert.equal(outletOf("https://t.co/abc", "a blog post", OUTLETS), null);
  assert.equal(outletOf("https://notcnn.com/a", "", OUTLETS), null);
});

test("a printed source name matches an outlet only when it is the whole text", () => {
  assert.equal(byName(" fox news ", OUTLETS).name, "Fox News");
  assert.equal(byName("Fox News host says", OUTLETS), null);
});
