// Facts First content script: extracts the article, and mirrors the panel's result onto
// the page (loaded-word highlights, neutral wording, facts-first blur, scroll to sentence).
// Loaded with vendor/Readability.js and textmap.js; may be injected twice, so guard.
if (!window.__factsFirst) {
  window.__factsFirst = true;

  const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "INPUT", "SELECT"]);
  const state = { ranges: {}, swaps: [], blurred: [], gate: null, resultKey: null, revealed: false };

  const style = document.createElement("style");
  style.textContent = `
    ::highlight(ff-loaded) { background-color: rgba(255, 196, 0, 0.35); }
    ::highlight(ff-quoted) { background-color: rgba(150, 150, 150, 0.25); }
    ::highlight(ff-focus) { background-color: rgba(120, 190, 255, 0.45); }
    .ff-neutral { text-decoration: underline dotted 2px; text-underline-offset: 3px; cursor: help; }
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
        SKIP.has(n.parentElement?.tagName) || n.parentElement?.closest(".ff-gate")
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
    CSS.highlights.delete("ff-focus");
    for (const { span, original } of state.swaps.reverse()) {
      if (span.isConnected) span.replaceWith(document.createTextNode(original));
    }
    state.swaps = [];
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

    const nodes = textNodes();
    const map = textmap.indexed(nodes.map((n) => n.data));
    const words = [];
    for (const s of result.sentences) {
      const range = toRange(nodes, map.locate(s.text));
      if (!range) continue;
      state.ranges[s.id] = range;
      for (const w of s.loaded) {
        const wr = toRange(nodes, map.locateSpan(s.text, w.start, w.end));
        if (wr) words.push({ range: wr, word: w });
      }
    }

    // Neutral wording: only words inside one text node (live ranges keep the rest valid).
    const marks = [];
    const quotedMarks = [];
    for (const { range, word } of words) {
      if (word.quoted) {
        quotedMarks.push(range); // the speaker's word: never swapped
      } else if (neutralWording && word.neutral && range.startContainer === range.endContainer) {
        const original = range.toString();
        const span = document.createElement("span");
        span.className = "ff-neutral";
        span.title = `Original: ${original}`;
        range.surroundContents(span);
        span.textContent = word.neutral;
        state.swaps.push({ span, original });
        const r = document.createRange();
        r.selectNodeContents(span);
        marks.push(r);
      } else {
        marks.push(range);
      }
    }
    CSS.highlights.set("ff-loaded", new Highlight(...marks));
    CSS.highlights.set("ff-quoted", new Highlight(...quotedMarks));
    if (factsFirst && !state.revealed) blur();
    return { located: Object.keys(state.ranges).length, total: result.sentences.length };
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

  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    if (msg.type === "extract") reply(extract());
    else if (msg.type === "apply") {
      try {
        reply(apply(msg));
      } catch (e) {
        reply({ error: String(e) });
      }
    }
    else if (msg.type === "scrollTo") reply(scrollTo(msg.sentenceId));
    else if (msg.type === "clear") reply(clear());
  });
}
