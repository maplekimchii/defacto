// One-line summary for the on-page chip, and lean evidence as page marks.
// Classic script shared with onpage.js via `summary`.
var summary = (() => {
  const isLean = (m) => m.types?.some((t) => t.type === "lean");

  function chip(result, coverage, lean) {
    const loaded = result.sentences.reduce((n, s) => n + s.marks.filter((m) => !m.quoted && !isLean(m)).length, 0);
    const quotes = result.sentences.filter((s) => s.quoted >= 0.6).length;
    const parts = [];
    if (loaded) parts.push(`${loaded} loaded`);
    if (quotes) parts.push(`${quotes} quote${quotes === 1 ? "" : "s"}`);
    if (coverage?.not_here?.length) parts.push(`${coverage.not_here.length} not in this article`);
    if (lean?.label) parts.push(lean.label === "centre" ? "no clear lean" : `leans ${lean.label}`);
    return parts.length ? parts.join(" · ") : "No loaded wording found";
  }

  // Each evidence span becomes a mark on the first sentence that contains it, unless those
  // words are already marked (the existing mark and its card win).
  function addLeanMarks(result, lean) {
    for (const e of lean?.evidence || []) {
      for (const s of result.sentences) {
        const start = s.text.indexOf(e.quote);
        if (start < 0) continue;
        const end = start + e.quote.length;
        if (!s.marks.some((m) => m.start < end && start < m.end))
          s.marks.push({
            start, end, text: e.quote, source: "ai", neutral: null, quoted: false, attributed_to: null,
            types: [{ type: "lean", label: `Lean evidence (${e.axis})`, why: e.why }],
          });
        break;
      }
    }
    return result;
  }

  return { chip, addLeanMarks };
})();

if (typeof module !== "undefined") module.exports = summary;
