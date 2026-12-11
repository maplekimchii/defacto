// defacto on-page UI: a chip (bottom right), a drawer, and a hover card on marked words.
// Everything lives in one shadow root so site styles cannot break it and it cannot break
// the site. Marking the article itself is content.js (window.__defacto).
if (!window.__defactoUI) {
  const D = window.__defacto;
  const START = "uv run --env-file .env uvicorn factsfirst.server:app --port 8000";
  const ui = { phase: "idle", result: null, coverage: null, lean: null, photo: null, yours: null, ask: true, error: null, factsFirst: false, neutralAll: false, drawer: false, shown: false, scanning: false, scanned: 0 };

  // Tiny DOM builder: text only ever goes in through textContent.
  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) el.append(kid);
    return el;
  }

  const host = document.createElement("defacto-ui");
  const root = host.attachShadow({ mode: "open" });
  root.append(
    h("style", null, `
      :host { all: initial; }
      * { box-sizing: border-box; font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; }
      .chip, .drawer, .card { position: fixed; z-index: 2147483647; background: #101314; color: #e8e6e3;
        border: 1px solid #2c3236; box-shadow: 0 8px 28px rgba(0,0,0,.45); font-size: 13px; line-height: 1.45; }
      .chip { right: 16px; bottom: 16px; border-radius: 999px; padding: 9px 14px; cursor: pointer; display: flex; gap: 8px;
        align-items: center; max-width: min(620px, calc(100vw - 32px)); }
      .chip:hover { border-color: #ffc400; }
      .chip b { color: #ffc400; font-weight: 700; letter-spacing: .02em; }
      .chip .x { opacity: .55; padding: 0 2px; }
      .chip .x:hover { opacity: 1; }
      .note { right: 16px; bottom: 62px; border-radius: 10px; padding: 10px 12px; max-width: 340px; }
      code { font-family: ui-monospace, Menlo, monospace; font-size: 11.5px; background: #1b2023; padding: 2px 5px; border-radius: 4px; word-break: break-all; }
      .card { border-radius: 10px; padding: 12px 14px; width: 300px; }
      .card q { display: block; font-weight: 600; margin-bottom: 6px; quotes: "“" "”"; }
      .type { margin: 4px 0; }
      .type span, .tag { color: #ffc400; font-weight: 600; }
      .dim { color: #9aa3a8; }
      .row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
      button.b { background: #1b2023; color: #e8e6e3; border: 1px solid #39424a; border-radius: 6px; padding: 6px 10px; font-size: 12.5px; cursor: pointer; }
      button.b:hover { border-color: #ffc400; }
      button.b.primary { background: #ffc400; color: #101314; border-color: #ffc400; font-weight: 600; }
      .drawer { top: 0; right: 0; bottom: 0; width: min(400px, 100vw); border-width: 0 0 0 1px; padding: 18px 18px 80px; overflow-y: auto; }
      .drawer h1 { font-size: 13px; margin: 0; color: #ffc400; letter-spacing: .04em; }
      .drawer h2 { font-size: 19px; line-height: 1.3; margin: 10px 0 4px; font-weight: 650; }
      .drawer h3 { font-size: 11.5px; text-transform: uppercase; letter-spacing: .08em; color: #9aa3a8; margin: 20px 0 6px; font-weight: 600; }
      .drawer ul { margin: 0; padding: 0; list-style: none; }
      .drawer li { padding: 7px 0; border-top: 1px solid #1f2529; }
      .drawer li.go { cursor: pointer; }
      .drawer li.go:hover { color: #ffc400; }
      .head { display: flex; justify-content: space-between; align-items: center; }
      label { display: flex; gap: 8px; align-items: center; padding: 4px 0; cursor: pointer; }
      a { color: #8fc7ff; }
      .shots { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 6px; }
      figure { margin: 0; }
      figure img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; border-radius: 6px; background: #1b2023; display: block; }
      .axis { display: grid; grid-template-columns: 70px 1fr 150px; gap: 8px; align-items: center; margin: 6px 0; }
      .track { position: relative; height: 4px; border-radius: 2px; background: linear-gradient(90deg, #5b8def, #39424a 50%, #e0605a); }
      .track i { position: absolute; top: -4px; width: 12px; height: 12px; margin-left: -6px; border-radius: 50%; background: #e8e6e3; border: 2px solid #101314; }
      input.in { flex: 1; min-width: 0; background: #1b2023; color: #e8e6e3; border: 1px solid #39424a; border-radius: 6px; padding: 6px 8px; font-size: 12.5px; }
    `),
  );
  const layer = h("div");
  root.append(layer);

  const send = (msg) => chrome.runtime.sendMessage(msg);
  const apply = () => D.apply({ result: ui.result, factsFirst: ui.factsFirst, neutralWording: ui.neutralAll });

  async function analyze() {
    ui.phase = "loading";
    ui.error = null;
    render();
    const ex = D.extract();
    if (ex.error) return fail("No article found on this page.");
    const res = await send({ type: "api", path: "/analyze", body: { title: ex.title, text: ex.text, engine: "local" } });
    if (!res?.ok) return fail(res?.status === 0 ? "offline" : res?.data?.detail || `Server error (HTTP ${res?.status})`);
    ui.result = res.data;
    ui.coverage = null;
    ui.lean = null;
    ui.photo = null;
    ui.yours = null;
    ui.article = ex;
    if (ui.result.claims) { // both need Claude
      findCoverage();
      findLean();
      findPhoto();
    }
    // Ask for the reader's own rating before any mark shows, so the marks cannot sway it.
    if (ui.ask) {
      ui.phase = "rate";
      render();
    } else reveal(null);
  }

  // Show the marks. `yours` is the reader's 1-5 rating, or null when they skipped the question.
  function reveal(yours) {
    ui.yours = yours;
    ui.phase = "done";
    try {
      apply();
    } catch (e) {
      return fail(String(e));
    }
    send({ type: "save-tab", value: { result: ui.result, engine: "local", fromPage: true } });
    if (yours) send({ type: "api", path: "/rating", body: { url: location.href, title: ui.article.title, yours, defacto: ui.result.rating.score } });
    render();
  }

  // Where the article leans, judged from its text with outlet names hidden. The server also
  // adds the article to the reader's local history.
  async function findLean() {
    const result = ui.result;
    const res = await send({ type: "api", path: "/lean", body: { title: ui.article.title, text: ui.article.text, url: location.href } });
    if (ui.result !== result || !res?.ok) return;
    ui.lean = res.data;
    summary.addLeanMarks(result, ui.lean);
    if (ui.phase === "done") try { apply(); } catch {}
    render();
  }

  // The article's lead photo: the first large image in the article, else the page's og:image.
  function leadPhoto() {
    const img = [...document.querySelectorAll("article img, main img, figure img")].find((i) => i.naturalWidth >= 400 && i.naturalHeight >= 200);
    const url = img?.currentSrc || img?.src || document.querySelector('meta[property="og:image"]')?.content;
    if (!url?.startsWith("http")) return null;
    return { image_url: url, alt: img?.alt || "", caption: (img?.closest("figure")?.querySelector("figcaption")?.textContent || "").replace(/\s+/g, " ").trim().slice(0, 400) };
  }

  // How the lead photo shows its subject. defacto only describes the photo; it never changes it.
  async function findPhoto() {
    const result = ui.result, lead = leadPhoto();
    if (!lead) return;
    const res = await send({ type: "api", path: "/photo", body: { ...lead, title: ui.article.title } });
    if (ui.result !== result) return;
    ui.photo = { ...lead, ...(res?.ok ? res.data : {}) };
    render();
  }

  function photoSection() {
    const p = ui.photo;
    const others = (ui.coverage?.articles || []).filter((a) => a.image);
    if (!p || !(p.tag || others.length)) return null;
    const shot = (src, label, url) => h("figure", null, h("img", { src, alt: "", loading: "lazy", referrerpolicy: "no-referrer" }), h("figcaption", { class: "dim" }, url ? link(label, url) : label));
    return [
      h("h3", null, "The photo"),
      p.tag && [h("div", null, h("span", { class: "tag" }, p.tag === "neutral" ? "Neutral" : p.tag === "flattering" ? "Flattering" : "Unflattering"), ` · ${p.depiction}`), h("div", { class: "dim" }, p.reason)],
      others.length ? [h("div", { class: "dim" }, "The photo each outlet chose for this story:"),
        h("div", { class: "shots" }, shot(p.image_url, "This article"), others.map((a) => shot(a.image, a.outlet, a.url)))] : null,
    ];
  }

  const AXES = [["economic", "Economic", "left", "right"], ["social", "Social", "progressive", "conservative"]];
  const side = (v, neg, pos) => v == null ? "no signal" : Math.abs(v) < 0.5 ? "balanced" : `${Math.abs(v) >= 1.5 ? "clearly" : "somewhat"} ${v < 0 ? neg : pos}`;

  function leanSection() {
    const l = ui.lean;
    if (!l) return null;
    if (l.message) return [h("h3", null, "Lean"), h("div", { class: "dim" }, l.message)];
    return [
      h("h3", null, "Lean (estimate from the text)"),
      h("div", null, h("span", { class: "tag" }, l.label ? (l.label === "centre" ? "No clear lean" : `Leans ${l.label}`) : "Not enough signal"), l.summary ? ` · ${l.summary}` : ""),
      AXES.map(([key, name, neg, pos]) => h("div", { class: "axis" },
        h("span", { class: "dim" }, name), h("span", { class: "track" }, l[key] != null && h("i", { style: `left:${((l[key] + 2) / 4) * 100}%` })), h("span", { class: "dim" }, side(l[key], neg, pos)))),
      l.evidence.length ? h("ul", null, l.evidence.map((e) => h("li", null, `“${e.quote}”`, h("div", { class: "dim" }, `${e.axis} · ${e.why}`)))) : null,
      h("div", { class: "dim" }, "Judged with outlet names hidden. An estimate, not a measurement. Words marked in blue in the article are evidence for it."),
      h("div", null, link("See where this puts you among outlets", "http://localhost:8000/app#chart")),
    ];
  }

  // Other outlets on the same story. Runs by itself after the analysis; `compareUrl` is the
  // reader's own pick from the paste box.
  async function findCoverage(compareUrl) {
    const result = ui.result;
    ui.coverage = { loading: true };
    render();
    const res = await send({ type: "api", path: "/coverage", body: {
      title: ui.article.title, text: ui.article.text, url: location.href,
      query: result.headline.neutral || ui.article.title, compare_url: compareUrl || null } });
    if (ui.result !== result) return; // re-analyzed meanwhile
    ui.coverage = res?.ok ? res.data : { articles: [], shared: [], only_here: [], not_here: [], message: "Other coverage is unavailable right now." };
    render();
  }

  const LEAN = { left: "left-leaning outlet", centre: "centre outlet", right: "right-leaning outlet" };
  const link = (text, url) => h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text);

  function coverageSection() {
    const c = ui.coverage;
    if (!c) return null;
    const group = (title, items, row) => items.length ? [h("h3", null, title), h("ul", null, items.map((i) => h("li", null, row(i))))] : null;
    let input;
    return [
      h("h3", null, "Same story, other outlets"),
      c.loading ? h("div", { class: "dim" }, "Looking for other coverage…") : [
        c.message && h("div", { class: "dim" }, c.message),
        c.articles.length ? h("ul", null, c.articles.map((a) => h("li", null, h("span", { class: "dim" }, `${LEAN[a.lean] || "outlet"} · `), link(a.outlet, a.url), h("div", { class: "dim" }, a.title)))) : null,
        group("Not in this article", c.not_here, (i) => [i.text, " ", h("span", { class: "dim" }, "("), i.sources.map((s, n) => [n ? ", " : "", link(s.outlet, s.url)]), h("span", { class: "dim" }, ")")]),
        group("Only in this article", c.only_here, (t) => t),
        group("In this article and others", c.shared, (t) => t),
        h("div", { class: "row" },
          (input = h("input", { class: "in", type: "url", placeholder: "Paste another article's link" })),
          h("button", { class: "b", onclick: () => input.value.trim() && findCoverage(input.value.trim()) }, "Compare")),
      ],
    ];
  }

  // ---- posts on X (experimental) ----
  // Nothing leaves the page until the reader presses "Scan posts"; scanning ends with Stop or the tab.
  const ON_X = /(^|\.)(x|twitter)\.com$/.test(location.hostname);
  const sentPosts = new WeakSet();
  let scanTimer = null;

  async function scanPosts() {
    const els = [...document.querySelectorAll('[data-testid="tweetText"]')].filter((el) => !sentPosts.has(el) && el.textContent.trim().length > 20).slice(0, 20);
    if (!els.length) return;
    els.forEach((el) => sentPosts.add(el));
    const res = await send({ type: "api", path: "/posts", body: { texts: els.map((el) => el.textContent) } });
    if (!ui.scanning || !res?.ok) return;
    res.data.marks.forEach((marks, i) => els[i].isConnected && marks.length && D.markIn(els[i], marks));
    ui.scanned += els.length;
    render();
  }

  function toggleScan() {
    ui.scanning = !ui.scanning;
    clearInterval(scanTimer);
    if (ui.scanning) {
      scanPosts();
      scanTimer = setInterval(scanPosts, 1500); // ponytail: polling, not interception; X's own requests if this ever lags the scroll
    }
    render();
  }

  function fail(message) {
    ui.phase = "error";
    ui.error = message;
    render();
  }

  // ---- hover card ----
  let card = null; // { el, id }
  let hideTimer = null;

  function cardFor(m) {
    const k = m.mark;
    const swapped = !!m.span;
    const original = swapped ? m.original : k.text;
    const kids = [h("q", null, original)];
    for (const t of k.types) kids.push(h("div", { class: "type" }, h("span", null, t.label), t.why ? ` · ${t.why}` : ""));
    if (!k.types.length) kids.push(h("div", { class: "type" }, h("span", null, "Loaded word"), " · weighted heavily by the bias model"));
    if (k.types.some((t) => t.type === "identity_detail")) kids.push(h("div", { class: "dim" }, "This detail may not be needed for the story."));
    if (k.attributed_to)
      kids.push(h("div", null, "Described by: ", h("b", null, k.attributed_to), k.attributed_to === "the writer" ? " (no source given)" : ""));
    const sw = ui.result?.sentences[m.sentenceId]?.swap;
    const moved = (t) => `the bias score ${t.to < t.from ? "falls" : "rises"} from ${t.from.toFixed(2)} to ${t.to.toFixed(2)}`;
    if (sw?.names) kids.push(h("div", { class: "dim" }, `With names hidden (“${sw.names.text}”), ${moved(sw.names)}: ${sw.names.to < sw.names.from ? "the names drive this more than the wording" : "the names were holding the score down"}.`));
    if (sw?.flip) kids.push(h("div", { class: "dim" }, `With the group swapped (“${sw.flip.text}”), ${moved(sw.flip)}: the detector treats the two groups differently.`));
    if (k.quoted) kids.push(h("div", { class: "dim" }, "Inside a quote: the speaker's words, not the outlet's. Never changed."));
    else if (k.neutral != null) {
      kids.push(h("div", null, "Neutral: ", k.neutral === "" ? h("i", null, "remove these words") : h("b", null, `“${k.neutral}”`)));
      if (swapped) kids.push(h("div", { class: "dim" }, "Changed by defacto. Hover shows the original above."));
      if (D.canSwap(m) || swapped)
        kids.push(
          h("div", { class: "row" },
            h("button", { class: `b ${swapped ? "" : "primary"}`, onclick: () => { swapped ? D.restore(m.id) : D.swap(m.id); hideCard(); } },
              swapped ? "Show original" : k.neutral === "" ? "Remove" : "Use neutral words"),
          ),
        );
    }
    return h("div", { class: "card", onmouseenter: () => clearTimeout(hideTimer), onmouseleave: hideCard }, kids);
  }

  function showCard(m, x, y) {
    if (card?.id === m.id) return;
    hideCard();
    const el = cardFor(m);
    layer.append(el);
    const w = 300, hgt = el.offsetHeight || 160;
    el.style.left = `${Math.max(8, Math.min(x - 40, innerWidth - w - 8))}px`;
    el.style.top = `${y + 18 + hgt > innerHeight ? Math.max(8, y - hgt - 14) : y + 18}px`;
    card = { el, id: m.id };
  }

  function hideCard() {
    clearTimeout(hideTimer);
    card?.el.remove();
    card = null;
  }

  let frame = 0;
  document.addEventListener("mousemove", (e) => {
    if (frame || !(ui.phase === "done" || ui.scanning)) return;
    const onUI = e.target === host; // events from inside the shadow root are retargeted to the host
    frame = requestAnimationFrame(() => {
      frame = 0;
      if (onUI) return clearTimeout(hideTimer);
      const m = D.markAt(e.clientX, e.clientY);
      if (m) {
        clearTimeout(hideTimer);
        showCard(m, e.clientX, e.clientY);
      } else if (card) {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hideCard, 250); // time to move onto the card
      }
    });
  }, { passive: true });
  document.addEventListener("scroll", hideCard, { passive: true, capture: true });

  // ---- chip + drawer ----
  function chip() {
    if (ON_X)
      return h("div", { class: "chip", role: "button", tabindex: "0", onclick: toggleScan },
        h("b", null, "defacto"), h("span", null, ui.scanning ? `Scanning posts (${ui.scanned} read) · experimental` : "Scan posts for loaded wording"),
        ui.scanning ? h("button", { class: "b" }, "Stop") : h("span", { class: "x", title: "Hide", onclick: (e) => { e.stopPropagation(); toggle(false); } }, "×"));
    if (ui.phase === "rate")
      return h("div", { class: "chip" }, h("b", null, "defacto"), h("span", null, "Before the marks: how biased is this article?"),
        [1, 2, 3, 4, 5].map((n) => h("button", { class: "b", title: n === 1 ? "Not biased" : n === 5 ? "Very biased" : "", onclick: () => reveal(n) }, String(n))),
        h("button", { class: "b", onclick: () => reveal(null) }, "Skip"));
    const label =
      ui.phase === "idle" ? "Analyze this article"
      : ui.phase === "loading" ? "Analyzing…"
      : ui.phase === "error" ? (ui.error === "offline" ? "Server not running" : ui.error)
      : summary.chip(ui.result, ui.coverage?.loading ? null : ui.coverage, ui.lean);
    const click = ui.phase === "idle" || ui.phase === "error" ? analyze : ui.phase === "done" ? () => { ui.drawer = !ui.drawer; render(); } : null;
    return h("div", { class: "chip", role: "button", tabindex: "0", onclick: click, onkeydown: (e) => e.key === "Enter" && click?.() },
      h("b", null, "defacto"), h("span", null, label),
      h("span", { class: "x", title: "Hide", onclick: (e) => { e.stopPropagation(); toggle(false); } }, "×"));
  }

  function drawer() {
    const r = ui.result;
    const check = (label, key, on) =>
      h("label", null, h("input", { type: "checkbox", checked: ui[key], onchange: (e) => { ui[key] = e.target.checked; on(); } }), label);
    return h("div", { class: "drawer" },
      h("div", { class: "head" }, h("h1", null, "DEFACTO"), h("button", { class: "b", onclick: () => { ui.drawer = false; render(); } }, "Close")),
      r.headline.neutral ? [h("h2", null, r.headline.neutral), h("div", { class: "dim" }, `Original: ${r.headline.original}`)] : h("h2", null, r.headline.original),
      r.claims == null && h("div", { class: "dim" }, "Claude is off: showing the bias model's marks only."),
      h("h3", null, "Bias rating, 1 to 5"),
      h("div", null, ui.yours ? [`You: `, h("b", null, String(ui.yours)), " · "] : null, "defacto: ", h("b", null, String(r.rating.score))),
      h("div", { class: "dim" }, `${r.rating.flagged} of the writer's ${r.rating.own} own sentences carry a mark. 1 is none; 2, 3, 4 and 5 start at any, 10%, 20% and 35%.`),
      r.claims?.length ? [h("h3", null, "What the article says"),
        h("ul", null, r.claims.map((c) => h("li", { class: "go", title: "Show in the article", onclick: () => D.scrollTo(c.source_ids[0]) }, c.text)))] : null,
      r.sourcing && [h("h3", null, "Who is quoted"), h("div", null, r.sourcing.one_sided && h("span", { class: "tag" }, "One-sided · "), r.sourcing.summary)],
      leanSection(),
      coverageSection(),
      photoSection(),
      h("h3", null, "View"),
      check("Facts first: blur the article until I ask", "factsFirst", apply),
      check("Neutral wording for every marked word", "neutralAll", apply),
      check("Ask for my rating before showing marks", "ask", () => chrome.storage.local.set({ askRating: ui.ask })),
      h("div", { class: "row" },
        h("button", { class: "b", onclick: () => { ui.neutralAll = false; D.restoreAll(); render(); } }, "Restore all"),
        h("button", { class: "b", onclick: analyze }, "Re-analyze"),
        h("button", { class: "b", onclick: () => send({ type: "open-panel" }) }, "Open full panel"),
        h("button", { class: "b", onclick: () => window.open("http://localhost:8000/app#read=" + encodeURIComponent(location.href.split("#")[0]), "_blank", "noopener") }, "Read as one brief")),
      r.truncated && h("div", { class: "dim" }, "Long article: only the first 150 sentences were analyzed."));
  }

  function render() {
    hideCard();
    layer.replaceChildren();
    if (!ui.shown) return;
    if (ui.phase === "error" && ui.error === "offline")
      layer.append(h("div", { class: "chip note" }, h("span", null, "Start the server in the project folder: ", h("code", null, START))));
    if (ui.drawer && ui.phase === "done") layer.append(drawer());
    layer.append(chip());
  }

  function toggle(show = !ui.shown) {
    ui.shown = show;
    if (show && !host.isConnected) document.documentElement.append(host);
    render();
    return ui.shown;
  }

  // The side panel ran an analysis for this tab: show the same result here.
  function adopt(result) {
    ui.result = result;
    ui.phase = "done";
    if (ui.shown) render();
  }

  chrome.storage.local.get("askRating").then((v) => { if (v.askRating === false) ui.ask = false; });

  window.__defactoUI = { toggle, adopt, ui, analyze };

  // Show the chip by itself only on pages that say they are articles.
  const looksLikeArticle =
    document.querySelector('meta[property="og:type"][content="article"]') ||
    [...document.querySelectorAll('script[type="application/ld+json"]')].some((s) => /"articleBody"|NewsArticle/.test(s.textContent));
  if (looksLikeArticle || ON_X) toggle(true);

  // Background reading history: every article page gets a lean estimate, without pressing Analyze.
  // The server decides: only when the reader left this on, only for known outlets, once per article.
  if (looksLikeArticle && !ON_X) {
    const ex = D.extract();
    if (!ex.error) send({ type: "api", path: "/lean", body: { title: ex.title, text: ex.text, url: location.href.split("#")[0], background: true } });
  }
}
