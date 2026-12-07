// What counts as the article. Classic script, shared with content.js via `article`;
// pure functions so Node can test them.
var article = (() => {
  // News sites publish the clean body in schema.org JSON-LD (NewsArticle.articleBody):
  // no menus, captions, teasers or ads. Returns the longest one, or null.
  function ldArticle(scripts) {
    let best = null;
    const walk = (o) => {
      if (!o || typeof o !== "object") return;
      if (typeof o.articleBody === "string" && o.articleBody.trim().length >= 500 && (!best || o.articleBody.length > best.text.length)) {
        // Paragraphs come as newlines or double spaces; promos can sit between them.
        const text = o.articleBody
          .replace(/\s(?:[A-Z0-9][A-Z0-9'’:,&.-]*\s+){4,}(?=["“]?[A-Z][a-z])/g, "\n")
          .split(/\n+|\s{2,}/)
          .filter((t) => keepParagraph({ text: t, linkChars: 0, inFigure: false }))
          .map((t) => t.trim())
          .join("\n");
        best = { title: typeof o.headline === "string" ? o.headline : "", text };
      }
      Object.values(o).forEach(walk);
    };
    for (const s of scripts) {
      try {
        walk(JSON.parse(s));
      } catch {}
    }
    return best;
  }

  const WIDGET = /^(listen|watch|download|subscribe|sign up|follow|share|advertisement|read more|click here|related)\b/i;

  // A paragraph from Readability's output: keep body prose, drop captions, link teasers,
  // ALL-CAPS promos and short widget lines.
  function keepParagraph({ text, linkChars, inFigure }) {
    const t = text.trim();
    if (!t || inFigure) return false;
    if (linkChars / t.length > 0.5) return false;
    if (WIDGET.test(t) || /\b(photograph|photo|image|illustration):/i.test(t)) return false;
    const letters = t.replace(/[^A-Za-z]/g, "");
    if (letters.length > 10 && letters === letters.toUpperCase()) return false;
    const words = t.split(/\s+/).length;
    return words >= 8 || /[.!?]["”’']?$/.test(t);
  }

  return { ldArticle, keepParagraph };
})();

if (typeof module !== "undefined") module.exports = article;
