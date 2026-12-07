const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const mod = { exports: {} };
new Function("module", fs.readFileSync(path.join(__dirname, "article.js"), "utf8"))(mod);
const { ldArticle, keepParagraph } = mod.exports;

const body = "Senate Democrats are eyeing a move. ".repeat(20);

test("takes articleBody from JSON-LD, including @graph and arrays", () => {
  const scripts = [
    '{"@type":"WebPage","name":"x"}',
    JSON.stringify({ "@graph": [{ "@type": "NewsArticle", headline: "Schumer eyes filibuster", articleBody: body }] }),
  ];
  assert.deepStrictEqual(ldArticle(scripts), { title: "Schumer eyes filibuster", text: body.trim() });
});

test("ignores short or broken JSON-LD", () => {
  assert.strictEqual(ldArticle(['{"articleBody":"Too short."}', "{not json"]), null);
});

test("keeps a body paragraph", () => {
  assert.ok(keepParagraph({ text: "The council voted 5-4 to approve the budget after a long meeting.", linkChars: 0, inFigure: false }));
});

test("drops captions, teasers, promos and widgets", () => {
  const drop = [
    { text: "A wolf in Haíɫzaqv Nation territory. Photograph: Kyle Artelle", linkChars: 0, inFigure: true },
    { text: "BATTLE LINES FORM AMONG SENATE DEMOCRATS AFTER RARE CONTESTED LEADERSHIP VOTE", linkChars: 0, inFigure: false },
    { text: "Read more: Schumer's rival reveals major rule change he would pursue", linkChars: 60, inFigure: false },
    { text: "Listen to this article", linkChars: 0, inFigure: false },
    { text: "Download the CNN App", linkChars: 0, inFigure: false },
  ];
  for (const p of drop) assert.ok(!keepParagraph(p), p.text);
});

test("keeps a short quote that ends a sentence", () => {
  assert.ok(keepParagraph({ text: '"If they win the presidency, it\'s gone," Johnson said.', linkChars: 0, inFigure: false }));
});

test("splits JSON-LD paragraphs and drops promos inside them", () => {
  const p1 = "Senate Democrats are eyeing a move that Republicans refused to take while in the majority. ".repeat(4).trim();
  const p2 = '"It\'s something we are going to discuss at great length in our caucus," Schumer said. '.repeat(3).trim();
  const ld = JSON.stringify({ "@type": "NewsArticle", headline: "H", articleBody: `${p1}  BATTLE LINES FORM AMONG SENATE DEMOCRATS AFTER VOTE  ${p2}\n\nCLICK HERE TO DOWNLOAD THE FOX NEWS APP` });
  assert.strictEqual(ldArticle([ld]).text, `${p1}\n${p2}`);
});

test("cuts an ALL-CAPS promo glued to the next paragraph", () => {
  const p = "Senate Democrats are eyeing a move that Republicans refused to take while in the majority. ".repeat(6).trim();
  const ld = JSON.stringify({ articleBody: `${p} CLICK HERE TO DOWNLOAD THE FOX NEWS APP "If I can't convince somebody, then that's my problem," he said.` });
  assert.strictEqual(ldArticle([ld]).text, `${p}\n"If I can't convince somebody, then that's my problem," he said.`);
});
