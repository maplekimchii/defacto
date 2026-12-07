// Find server sentences in the live page's text nodes. Readability works on a copy of the
// page, so its text can differ from the live DOM in whitespace, quotes and dashes; both
// sides are compared after folding those. Positions are [chunkIndex, offset] in the
// original (unfolded) chunks. Classic script: shared with content.js via `textmap`.
var textmap = (() => {
  const FOLD = { "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " " };
  const fold = (ch) => FOLD[ch] || ch;
  const isSpace = (ch) => /\s/.test(ch);

  // Folded text of all chunks, plus each folded char's [chunk, offset] origin.
  function index(chunks) {
    let text = "";
    const origin = [];
    let lastSpace = true;
    chunks.forEach((chunk, c) => {
      for (let o = 0; o < chunk.length; o++) {
        const ch = fold(chunk[o]);
        if (isSpace(ch)) {
          if (lastSpace) continue;
          text += " ";
          lastSpace = true;
        } else {
          text += ch;
          lastSpace = false;
        }
        origin.push([c, o]);
      }
    });
    return { text, origin };
  }

  function normalize(s) {
    return index([s]).text.trim();
  }

  function span(origin, from, to) {
    const [ec, eo] = origin[to - 1];
    return { start: origin[from], end: [ec, eo + 1] };
  }

  function locate(chunks, sentence) {
    const { text, origin } = index(chunks);
    const needle = normalize(sentence);
    const at = needle ? text.indexOf(needle) : -1;
    return at < 0 ? null : span(origin, at, at + needle.length);
  }

  // A character range [start, end) of `sentence` (a word), located in the chunks.
  function locateSpan(chunks, sentence, start, end) {
    const { text, origin } = index(chunks);
    const needle = normalize(sentence);
    const at = needle ? text.indexOf(needle) : -1;
    if (at < 0) return null;
    const lead = sentence.length - sentence.trimStart().length;
    const from = at + normalize(sentence.slice(0, start)).length + (start > lead && isSpace(sentence[start - 1]) ? 1 : 0);
    const len = normalize(sentence.slice(start, end)).length;
    return len ? span(origin, from, from + len) : null;
  }

  return { locate, locateSpan, normalize };
})();

if (typeof module !== "undefined") module.exports = textmap;
