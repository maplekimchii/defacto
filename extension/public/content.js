// defacto content script: extracts the article and marks it up (marks from the server's
// `sentence.marks`, neutral wording word by word, facts-first blur, scroll to sentence).
// The on-page UI (chip, drawer, hover card) is onpage.js, which drives this through
// window.__defacto. Loaded with vendor/Readability.js, article.js and textmap.js; may be
// injected twice, so guard.
if (!window.__factsFirst) {
  window.__factsFirst = true;

  const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "INPUT", "SELECT"]);
  const state = { ranges: {}, marks: [], result: null, blurred: [], gate: null, resultKey: null, revealed: false };

  const style = document.createElement("style");
  style.textContent = `
    ::highlight(ff-loaded) { background-color: rgba(255, 196, 0, 0.35); }
    ::highlight(ff-quoted) { background-color: rgba(150, 150, 150, 0.25); }
    ::highlight(ff-lean) { background-color: rgba(120, 180, 255, 0.3); }
    ::highlight(ff-focus) { background-color: rgba(120, 190, 255, 0.45); }
    .ff-neutral { text-decoration: underline dotted 2px; text-underline-offset: 3px; cursor: help; }
    .ff-neutral:empty::before { content: "\\2038"; opacity: 0.7; }
    .ff-blur { filter: blur(7px) !important; transition: filter 0.3s; user-select: none; }
    .ff-gate { position: sticky; top: 12px; z-index: 2147483647; display: flex; justify-content: center; margin: 12px 0; }
    .ff-gate button { font: 600 14px/1 system-ui, sans-serif; padding: 10px 16px; border-radius: 999px; border: 0;
      background: #101314; color: #fff; box-shadow: 0 4px 16px rgba(0,0,0,.3); cursor: pointer; }`;
  document.documentElement.appendChild(style);

  // Only the article's own prose: JSON-LD articleBody when the site publishes it,
  // else Readability's pick filtered to body paragraphs (see article.js).
  function extract() {
    const ld = article.ldArticle([...document.querySelectorAll('script[type="application/ld+json"]')].map((s) => s.textContent));
    if (ld) return { title: ld.title || document.title, text: ld.text };
    let parsed = null;
    try {
      parsed = new Readability(document.cloneNode(true)).parse();
    } catch {}
    if (!parsed?.content) return { error: "no-article" };
    const doc = new DOMParser().parseFromString(parsed.content, "text/html");
    const text = [...doc.querySelectorAll("p")]
      .map((p) => ({
        text: p.textContent.replace(/\s+/g, " ").trim(),
        linkChars: [...p.querySelectorAll("a")].reduce((n, a) => n + a.textContent.trim().length, 0),
        inFigure: !!p.closest("figure, figcaption, aside, nav, li, footer"),
      }))
      .filter(article.keepParagraph)
      .map((p) => p.text)
      .join("\n");
    if (text.length < 200) return { error: "no-article" };
    return { title: parsed.title || document.title, text };
  }

  function textNodes() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) =>
        SKIP.has(n.parentElement?.tagName) || n.parentElement?.closest(".ff-gate, defacto-ui")
          ? NodeFilter.FILTER_REJECT
          : NodeFilter.FILTER_ACCEPT,
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    return nodes;
  }

  function toRange(nodes, loc) {
    if (!loc) return null;
    const r = document.createRange();
    r.setStart(nodes[loc.start[0]], loc.start[1]);
    r.setEnd(nodes[loc.end[0]], loc.end[1]);
    return r;
  }

  function clear() {
    CSS.highlights.delete("ff-loaded");
    CSS.highlights.delete("ff-quoted");
    CSS.highlights.delete("ff-lean");
    CSS.highlights.delete("ff-focus");
    restoreAll();
    state.marks = [];
    state.ranges = {};
    unblur();
  }

  function unblur() {
    state.blurred.forEach((el) => el.classList.remove("ff-blur"));
    state.blurred = [];
    state.gate?.remove();
    state.gate = null;
  }

  function blur() {
    const located = Object.values(state.ranges);
    if (!located.length) return;
    const r = document.createRange();
    r.setStart(located[0].startContainer, located[0].startOffset);
    const last = located[located.length - 1];
    r.setEnd(last.endContainer, last.endOffset);
    let box = r.commonAncestorContainer;
    if (box.nodeType !== 1) box = box.parentElement;
    if (box === document.body) return; // never blur the whole page
    const top = box.getBoundingClientRect().top + scrollY;
    // Hero image: the largest image inside the article, or in the 900px above it.
    const hero = [...document.images]
      .filter((img) => {
        const b = img.getBoundingClientRect();
        const y = b.top + scrollY;
        return b.width * b.height > 40000 && (box.contains(img) || (y < top && y > top - 900));
      })
      .sort((a, b) => b.width * b.height - a.width * a.height)[0];
    for (const el of [box, hero].filter(Boolean)) {
      el.classList.add("ff-blur");
      state.blurred.push(el);
    }
    state.gate = document.createElement("div");
    state.gate.className = "ff-gate";
    const button = document.createElement("button");
    button.textContent = "Show the article";
    button.onclick = () => {
      state.revealed = true;
      unblur();
    };
    state.gate.appendChild(button);
    box.before(state.gate);
  }

  function apply({ result, factsFirst, neutralWording }) {
    clear();
    const key = result.sentences.map((s) => `${s.id}:${s.text.length}`).join(",");
    // A new article, or Facts first switched off, re-arms the blur.
    if (key !== state.resultKey || !factsFirst) state.revealed = false;
    state.resultKey = key;

    state.result = result;
    const nodes = textNodes();
    const map = textmap.indexed(nodes.map((n) => n.data));
    for (const s of result.sentences) {
      const range = toRange(nodes, map.locate(s.text));
      if (!range) continue;
      state.ranges[s.id] = range;
      (s.marks || []).forEach((mark, k) => {
        const r = toRange(nodes, map.locateSpan(s.text, mark.start, mark.end));
        if (r) state.marks.push({ id: `${s.id}:${k}`, sentenceId: s.id, mark, range: r, span: null, original: null });
      });
    }
    if (neutralWording) state.marks.forEach((m) => swap(m.id, false));
    paint();
    if (factsFirst && !state.revealed) blur();
    return { located: Object.keys(state.ranges).length, total: result.sentences.length };
  }

  const markRange = (m) => {
    if (!m.span) return m.range;
    const r = document.createRange();
    r.selectNodeContents(m.span);
    return r;
  };

  function paint() {
    const live = state.marks.filter((m) => !m.span || m.span.isConnected);
    const isLean = (m) => m.mark.types.some((t) => t.type === "lean");
    CSS.highlights.set("ff-loaded", new Highlight(...live.filter((m) => !m.mark.quoted && !isLean(m)).map(markRange)));
    CSS.highlights.set("ff-lean", new Highlight(...live.filter(isLean).map(markRange)));
    CSS.highlights.set("ff-quoted", new Highlight(...live.filter((m) => m.mark.quoted).map(markRange)));
  }

  const canSwap = (m) => !m.mark.quoted && m.mark.neutral != null && m.range.startContainer === m.range.endContainer;

  // Replace one mark's words with its neutral wording. Only inside one text node, so the
  // other marks' live ranges stay valid. An empty replacement deletes the words; the span
  // then shows a caret so the change is still visible.
  function swap(id, repaint = true) {
    const m = state.marks.find((x) => x.id === id);
    if (!m || m.span || !canSwap(m)) return false;
    m.original = m.range.toString();
    m.span = document.createElement("span");
    m.span.className = "ff-neutral";
    m.range.surroundContents(m.span);
    m.span.textContent = m.mark.neutral;
    if (repaint) paint();
    return true;
  }

  function restore(id, repaint = true) {
    const m = state.marks.find((x) => x.id === id);
    if (!m?.span) return false;
    const text = document.createTextNode(m.original);
    if (m.span.isConnected) m.span.replaceWith(text);
    m.range = document.createRange();
    m.range.selectNodeContents(text);
    m.span = null;
    if (repaint) paint();
    return true;
  }

  function restoreAll() {
    [...state.marks].reverse().forEach((m) => restore(m.id, false));
    if (state.marks.length) paint();
  }

  // The mark under a screen point, for the hover card.
  function markAt(x, y) {
    for (const m of state.marks) {
      if (m.span && !m.span.isConnected) continue;
      for (const b of (m.span || m.range).getClientRects()) {
        if (x >= b.left - 1 && x <= b.right + 1 && y >= b.top - 1 && y <= b.bottom + 1) return m;
      }
    }
    return null;
  }

  function scrollTo(sentenceId) {
    const range = state.ranges[sentenceId];
    if (!range) return false;
    state.revealed = true;
    unblur();
    CSS.highlights.set("ff-focus", new Highlight(range));
    (range.startContainer.parentElement || document.body).scrollIntoView({ block: "center", behavior: "smooth" });
    return true;
  }

  // Marks on text outside an article (posts in a feed): offsets are into `el`'s own text.
  let extra = 0;
  function markIn(el, marks) {
    const nodes = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) nodes.push(walker.currentNode);
    const map = textmap.indexed(nodes.map((n) => n.data));
    const text = nodes.map((n) => n.data).join("");
    for (const mark of marks) {
      const r = toRange(nodes, map.locateSpan(text, mark.start, mark.end));
      if (r) state.marks.push({ id: `x:${extra++}`, sentenceId: null, mark, range: r, span: null, original: null });
    }
    // Posts scrolled away are removed from the page; forget their marks.
    state.marks = state.marks.filter((m) => m.sentenceId !== null || m.range.startContainer.isConnected);
    paint();
  }

  window.__defacto = { state, extract, apply, clear, swap, restore, restoreAll, canSwap, markAt, scrollTo, unblur, markIn };

  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    if (msg.type === "extract") reply(extract());
    else if (msg.type === "apply") {
      try {
        reply(apply(msg));
        window.__defactoUI?.adopt(msg.result); // the panel ran this analysis: show it on the chip too
      } catch (e) {
        reply({ error: String(e) });
      }
    }
    else if (msg.type === "toggle-chip") reply(window.__defactoUI?.toggle());
    else if (msg.type === "scrollTo") reply(scrollTo(msg.sentenceId));
    else if (msg.type === "clear") reply(clear());
  });
}
