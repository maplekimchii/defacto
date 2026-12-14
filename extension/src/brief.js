// Pure helpers for the app's views.
export const leanWords = (lean) => (lean.label === "centre" ? "no clear lean" : `leans ${lean.label}`);

// Dots that overlap are pushed apart until each pair is `min` apart: several outlets share the same
// rounded score, and a pile of dots reads as one. Distant dots do not move.
// ponytail: pairwise relaxation, fine for ~40 dots; d3-force if the chart grows.
export function spread(dots, min, rounds = 60) {
  const out = dots.map((d) => ({ ...d }));
  for (let r = 0; r < rounds; r++) {
    let moved = false;
    for (let i = 0; i < out.length; i++) for (let j = i + 1; j < out.length; j++) {
      let dx = out[j].x - out[i].x, dy = out[j].y - out[i].y;
      let dist = Math.hypot(dx, dy);
      if (dist >= min - 0.05) continue;
      if (dist < 0.01) { const a = (i * 7 + j * 13) % 6; dx = Math.cos(a); dy = Math.sin(a); dist = 1; } // same spot: a fixed direction per pair
      const push = (min - dist) / 2;
      out[i].x -= (dx / dist) * push; out[i].y -= (dy / dist) * push;
      out[j].x += (dx / dist) * push; out[j].y += (dy / dist) * push;
      moved = true;
    }
    if (!moved) break;
  }
  return out;
}

// Chart labels: right of the dot, else left, below, above or a corner, whichever first covers no
// earlier label and (when dots have a `radius`) no other dot, inside `width`; null when no place is free.
// ponytail: fixed candidates, first fit; a force layout if the chart gets denser than ~40 dots.
export function placeLabels(dots, lineHeight = 13, charWidth = 5.8, radius = 0, width = Infinity) {
  const placed = [];
  const hits = (c, w, p) => c.left < p.left + p.w && p.left < c.left + w && Math.abs(p.y - c.y) < lineHeight;
  return dots.map((d, n) => {
    const w = d.text.length * charWidth, g = Math.max(12, radius + 5);
    const sides = [
      { x: d.x + g, y: d.y + 4, anchor: "start", left: d.x + g },
      { x: d.x - g, y: d.y + 4, anchor: "end", left: d.x - g - w },
      { x: d.x, y: d.y + g + 10, anchor: "middle", left: d.x - w / 2 },
      { x: d.x, y: d.y - g - 2, anchor: "middle", left: d.x - w / 2 },
      ...(radius ? [
        { x: d.x + g - 3, y: d.y - g + 3, anchor: "start", left: d.x + g - 3 },
        { x: d.x + g - 3, y: d.y + g + 5, anchor: "start", left: d.x + g - 3 },
        { x: d.x - g + 3, y: d.y - g + 3, anchor: "end", left: d.x - g + 3 - w },
        { x: d.x - g + 3, y: d.y + g + 5, anchor: "end", left: d.x - g + 3 - w },
      ] : []),
    ];
    // A dot as a box the label's text line must not cross (text sits above its baseline `y`).
    const onDot = (c) => radius && dots.some((o, m) => m !== n && c.left < o.x + radius && o.x - radius < c.left + w && c.y - lineHeight + 2 < o.y + radius && o.y - radius < c.y + 2);
    const free = sides.find((c) => c.left >= 0 && c.left + w <= width && !placed.some((p) => hits(c, w, p)) && !onDot(c));
    if (!free) return null;
    placed.push({ left: free.left, y: free.y, w });
    return { x: free.x, y: free.y, anchor: free.anchor };
  });
}

// An outlet gets a dot only when it has a value on both plotted axes and at least three articles that showed a lean.
export const plottable = (outlets, x = "economic", y = "social") => outlets.filter((o) => o[x] != null && o[y] != null && o.scored >= 3);

// The reader's own bias ratings against defacto's, split by the lean of the article's text.
// A lean needs five rated articles (fewer says more about those articles than about the reader) and a gap of 0.3 or more.
export const RATED_MIN = 5;
export function ratingPattern(articles) {
  const rated = articles.filter((a) => a.yours != null && a.defacto != null);
  return ["left", "right"].flatMap((lean) => {
    const group = rated.filter((a) => a.label === lean);
    const gap = group.reduce((sum, a) => sum + a.yours - a.defacto, 0) / (group.length || 1);
    if (group.length < RATED_MIN || Math.abs(gap) < 0.3) return [];
    return [`On the ${group.length} articles you rated that lean ${lean}, you rate them ${Math.abs(gap).toFixed(1)} points ${gap < 0 ? "less" : "more"} biased than defacto does.`];
  });
}

// A brief's sentences grouped into its paragraphs (`para`); a sentence without one joins the first.
export const paragraphs = (sentences) => {
  const out = [];
  for (const s of sentences) (out[s.para || 0] ||= []).push(s);
  return out.filter(Boolean);
};

// A sentence cut into plain and marked pieces, in order. A mark that overlaps an earlier one is skipped.
export const segments = (text, marks) => {
  const out = [];
  let at = 0;
  for (const m of [...marks].sort((a, b) => a.start - b.start)) {
    if (m.start < at) continue;
    if (m.start > at) out.push({ text: text.slice(at, m.start), mark: null });
    out.push({ text: text.slice(m.start, m.end), mark: m });
    at = m.end;
  }
  if (at < text.length) out.push({ text: text.slice(at), mark: null });
  return out;
};

// Left, centre and right counts as whole percentages.
export const shares = (split) => {
  const n = split.left + split.centre + split.right;
  const pct = (v) => (n ? Math.round((v / n) * 100) : 0);
  return { left: pct(split.left), centre: pct(split.centre), right: pct(split.right), n };
};

export const storyKey = (urls) => [...urls].sort().join("\n");

// The story to offer after the open one: the next unread one down the feed, wrapping; any other story when all are read.
export const nextStory = (stories, openKey, seen) => {
  const at = stories.findIndex((s) => storyKey(s.urls) === openKey);
  const rest = [...stories.slice(at + 1), ...stories.slice(0, Math.max(at, 0))].filter((s) => storyKey(s.urls) !== openKey);
  return rest.find((s) => !seen.has(storyKey(s.urls))) || rest[0] || null;
};

// One plain sentence on how a feed's outlet mix differs from what the outlets published.
// Silent under 20 headlines; "tilts" means 15 points or more above the published share.
export const SERVED_MIN = 20;
export const steer = (surface, published) => {
  if (surface.n < SERVED_MIN) return null;
  const mine = shares(surface.split), base = shares(published);
  const side = ["left", "right"].sort((a, b) => (mine[b] - base[b]) - (mine[a] - base[a]))[0];
  if (mine[side] - base[side] < 15) return "This feed's mix is close to what the outlets published.";
  return `${mine[side]}% of the ${surface.n} news headlines this feed showed you came from ${side}-rated outlets. Those outlets published ${base[side]}% of the headlines of the outlets defacto follows.`;
};

// Who reported a sentence, as one number: -1 when only left-rated outlets did, +1 when only right-rated,
// near 0 when both sides or centre outlets did. `only` names the outlet when it alone reported it.
export const sourceMix = (sources, articles) => {
  const side = { left: -1, right: 1 };
  const lean = sources.reduce((sum, n) => sum + (side[articles[n].lean] || 0), 0) / (sources.length || 1);
  return { lean, only: sources.length === 1 && articles.length > 1 ? articles[sources[0]].outlet : null };
};

// A background for a lean in -1..1: blue left, red right, stronger further out, none near the middle.
export const tint = (lean) =>
  Math.abs(lean) < 0.25 ? "transparent" : `color-mix(in srgb, var(--color-data-categorical-${lean < 0 ? "blue" : "red"}) ${Math.round(10 + 25 * Math.min(1, Math.abs(lean)))}%, transparent)`;

// Marks (for `segments`) at the first place each phrase occurs in the text.
export const phraseMarks = (text, phrases) =>
  phrases.flatMap((p) => {
    const start = text.indexOf(p);
    return start < 0 ? [] : [{ start, end: start + p.length }];
  });

// A slanted paragraph cut into pieces, each flagged `loaded` (wording that carries the slant) and `added`
// (a passage the version added to the story). A loaded phrase can sit inside an added passage.
export const layers = (text, loaded, added) => {
  const spans = (phrases) => phraseMarks(text, phrases);
  const inside = (marks, at) => marks.some((m) => m.start <= at && at < m.end);
  const [L, A] = [spans(loaded), spans(added)];
  const cuts = [...new Set([0, text.length, ...[...L, ...A].flatMap((m) => [m.start, m.end])])].sort((a, b) => a - b);
  return cuts.slice(0, -1).map((start, i) => ({ text: text.slice(start, cuts[i + 1]), loaded: inside(L, start), added: inside(A, start) }));
};

// The side that is not covering a story two or more outlets of the other side cover: "left", "right" or null.
export const blindSpot = (split) => (split.left >= 2 && !split.right ? "right" : split.right >= 2 && !split.left ? "left" : null);

// The photos to show with a story. A slanted version (slant below or above 0) shows the photo an outlet on that
// side chose; the neutral version shows one from each side that has one, so the choices sit side by side.
// Falls back to any photo when that side has none. Each is {image, outlet, lean}.
export function photos(articles, slant = 0) {
  const seen = new Set();
  const pictured = articles.filter((a) => a.image && !seen.has(a.image) && seen.add(a.image));
  const from = (lean) => pictured.find((a) => a.lean === lean);
  if (slant) return [from(slant < 0 ? "left" : "right") || pictured[0]].filter(Boolean);
  const each = ["left", "centre", "right"].map(from).filter(Boolean);
  return each.length ? each : pictured.slice(0, 1);
}
