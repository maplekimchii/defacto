// One-line summary for the on-page chip. Classic script shared with onpage.js via `summary`.
var summary = (() => {
  function chip(result, coverage) {
    const loaded = result.sentences.reduce((n, s) => n + s.marks.filter((m) => !m.quoted).length, 0);
    const quotes = result.sentences.filter((s) => s.quoted >= 0.6).length;
    const parts = [];
    if (loaded) parts.push(`${loaded} loaded`);
    if (quotes) parts.push(`${quotes} quote${quotes === 1 ? "" : "s"}`);
    if (coverage?.not_here?.length) parts.push(`${coverage.not_here.length} not in this article`);
    return parts.length ? parts.join(" · ") : "No loaded wording found";
  }
  return { chip };
})();

if (typeof module !== "undefined") module.exports = summary;
