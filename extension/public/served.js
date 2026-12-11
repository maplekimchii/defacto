// defacto: on sites that arrange a feed for the reader (Google News, X, Reddit, ...), note which
// news outlets' headlines the feed puts on screen. Only the outlet and the headline of links to
// known news outlets are kept, in the file on the reader's computer; the server drops them when
// the reader switched background reading off. The app's "Your feeds" view shows the tally.
const served = (() => {
  const SURFACES = ["news.google.com", "x.com", "reddit.com", "facebook.com", "news.yahoo.com", "msn.com", "bing.com", "flipboard.com", "linkedin.com", "youtube.com", "threads.net", "bsky.app"];

  function surfaceOf(host) {
    host = host.replace(/^www\./, "").replace(/^twitter\.com$/, "x.com");
    return SURFACES.find((s) => host === s || host.endsWith("." + s)) || null;
  }

  // The outlet a link goes to: by its address, else by an outlet's domain printed on its card
  // (X hides the address behind t.co and prints "foxnews.com").
  function outletOf(href, text, outlets) {
    let host = "";
    try { host = new URL(href).hostname.toLowerCase(); } catch { /* not a link */ }
    const low = (text || "").toLowerCase();
    return outlets.find((o) => host === o.domain || host.endsWith("." + o.domain))
      || outlets.find((o) => new RegExp(`(^|[^a-z0-9.])${o.domain.replace(/\./g, "\\.")}($|[^a-z0-9])`).test(low))
      || null;
  }

  const byName = (text, outlets) => {
    const t = (text || "").trim().toLowerCase();
    return outlets.find((o) => o.name.toLowerCase() === t) || null;
  };

  function start() {
    const surface = surfaceOf(location.hostname);
    if (!surface || typeof chrome === "undefined" || !chrome.runtime?.sendMessage) return;
    const seen = new Set();
    const onScreen = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.bottom > 0 && r.top < innerHeight; };
    const clean = (s) => (s || "").replace(/\s+/g, " ").trim();

    chrome.runtime.sendMessage({ type: "api", path: "/outlets" }).then((res) => {
      const outlets = res?.ok ? res.data : null;
      if (!outlets) return;
      const scan = () => {
        const items = [];
        const add = (row, title) => {
          title = clean(title).slice(0, 200);
          const key = row.name + "|" + title;
          if (title.length < 20 || seen.has(key)) return;
          seen.add(key);
          items.push({ outlet: row.name, title });
        };
        // Google News hides the outlet's address: each story card prints the outlet's name.
        if (surface === "news.google.com") {
          for (const card of document.querySelectorAll("article")) {
            if (!onScreen(card)) continue;
            const link = [...card.querySelectorAll('a[href*="/read/"], a[href*="/articles/"]')].map((a) => clean(a.textContent || a.getAttribute("aria-label"))).sort((a, b) => b.length - a.length)[0];
            const row = [...card.querySelectorAll("div, span, a")].filter((e) => !e.childElementCount && e.textContent.length < 40).map((e) => byName(e.textContent, outlets)).find(Boolean);
            if (row && link) add(row, link);
          }
        }
        for (const a of document.querySelectorAll("a[href]")) {
          if (!onScreen(a)) continue;
          const text = clean(a.textContent), label = clean(a.getAttribute("aria-label"));
          const row = outletOf(a.href, text + " " + label, outlets);
          if (!row) continue;
          const heading = clean(a.closest("article, shreddit-post, [data-testid='tweet'], li")?.querySelector("h1, h2, h3, h4, [role='heading'], [slot='title']")?.textContent);
          add(row, [text, label, heading].sort((x, y) => y.length - x.length)[0].replace(new RegExp(`^${row.domain}\\s*`, "i"), ""));
        }
        if (items.length) chrome.runtime.sendMessage({ type: "api", path: "/served", body: { surface, items } });
      };
      scan();
      setInterval(scan, 4000); // feeds load more as the reader scrolls
    }).catch(() => {});
  }

  return { surfaceOf, outletOf, byName, start };
})();

if (typeof module !== "undefined") module.exports = served;
else served.start();
