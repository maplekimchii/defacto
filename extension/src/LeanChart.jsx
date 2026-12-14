// Outlets and the reader on two axes, each any of METRICS. Plain SVG; colours are Astryx tokens.
import { useEffect, useRef, useState } from "react";
import { placeLabels, spread } from "./brief.js";

export const LEAN_COLOR = {
  left: "var(--color-data-categorical-blue)",
  centre: "var(--color-data-neutral)",
  right: "var(--color-data-categorical-red)",
};
const R = 7;
const num = (v) => (v == null ? "no signal" : `${v > 0 ? "+" : ""}${v}`);

const pct = (v) => (v == null ? "no signal" : `${Math.round(v * 100)}%`);

// What an axis can show. Lean readings run -2..2 around 0 and share one scale; a `share` runs up from 0;
// an `own` reading is centred on 0 with a scale of its own.
export const METRICS = {
  tilt: { label: "Left-right lean", short: "lean", low: "leans left", high: "leans right", about: "how far an outlet's recent articles lean, estimated by Claude from the text with outlet names hidden" },
  economic: { label: "Economic lean", short: "economic", low: "economic left", high: "economic right", about: "lean on economic questions, estimated by Claude from the text with outlet names hidden" },
  social: { label: "Social lean", short: "social", low: "socially progressive", high: "socially conservative", about: "lean on social questions, estimated by Claude from the text with outlet names hidden" },
  local: { label: "Lean, defacto's own model", short: "our model", low: "leans left", high: "leans right", about: "how far an outlet's recent articles lean according to a model that runs on this machine, with no Claude call: a published left-centre-right classifier that defacto runs paragraph by paragraph, outlet names hidden, and then calibrates" },
  loaded: { label: "Loaded wording", short: "loaded", share: true, low: "plainer wording", high: "more loaded wording", about: "the share of an outlet's own sentences (quotes left out) that defacto's bias model flags as loaded wording" },
  opinion: { label: "Opinion", short: "opinion", share: true, low: "more plain fact", high: "more opinion", about: "the share of an outlet's own sentences (quotes left out) that defacto's second model does not label factual" },
  choice: { label: "Story choice", short: "story choice", own: true, low: "covers what the left covers", high: "covers what the right covers", about: "which side's outlets cover the same stories as this outlet (right-rated minus left-rated, among the others on each story, against the average outlet). It reads no text, only who published on what" },
};
// Ready-made charts: `x` runs across, `y` up, and `z`, when there is one, into the page (3D).
export const PRESETS = [
  { name: "Lean and loaded wording", x: "tilt", y: "loaded", z: null },
  { name: "Lean and opinion", x: "tilt", y: "opinion", z: null },
  { name: "Economic and social lean", x: "economic", y: "social", z: null },
  { name: "Lean and story choice", x: "tilt", y: "choice", z: null },
  { name: "Claude against our model", x: "tilt", y: "local", z: null },
  { name: "3D", x: "economic", y: "loaded", z: "social" },
];
export const show = (key, v) => (METRICS[key].share ? pct(v) : num(v));

// Half-width of a lean axis: the data's reach plus a margin, never less than 0.5 of the -2..2 scale.
export const reach = (values) => Math.min(2, Math.max(0.5, ...values.map((v) => Math.abs(v ?? 0))) * 1.2);

// The drawn range of each plotted reading: lean axes share one half-width, a share runs from 0 to just past its largest value.
export function ranges(keys, dots) {
  const lean = (k) => !METRICS[k].share && !METRICS[k].own;
  const r = reach(dots.flatMap((d) => keys.filter(lean).map((k) => d[k])));
  const one = (k) => {
    const most = Math.max(0, ...dots.map((d) => Math.abs(d[k] ?? 0)));
    return METRICS[k].share ? [0, Math.max(0.1, most) * 1.15] : METRICS[k].own ? [-Math.max(0.1, most * 1.2), Math.max(0.1, most * 1.2)] : [-r, r];
  };
  return Object.fromEntries(keys.map((k) => [k, one(k)]));
}
export function ticks(key, [, high]) {
  if (METRICS[key].share || METRICS[key].own) {
    const step = high > 0.4 ? (METRICS[key].own ? 0.2 : 0.1) : high > 0.16 ? 0.05 : 0.02;
    const up = Array.from({ length: Math.floor(high / step - 1e-9) }, (_, i) => Math.round((i + 1) * step * 100) / 100);
    return METRICS[key].own ? [...up.map((t) => -t), ...up] : up;
  }
  return [-2, -1, 1, 2].filter((t) => Math.abs(t) < high);
}

export function LeanChart({ outlets, reader, x: xKey = "economic", y: yKey = "social", articles = [], isMarginShown = false }) {
  const [hot, setHot] = useState(null); // name of the dot under the pointer
  // Drawn at the size it is shown, so text stays 12px on a phone; a narrow chart is taller than wide.
  const box = useRef(null);
  const [W, setW] = useState(960);
  useEffect(() => {
    const watch = new ResizeObserver(([e]) => setW(Math.max(320, Math.round(e.contentRect.width))));
    watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  const H = Math.round(W < 600 ? W * 1.25 : W * 0.66);
  const PAD = W < 600 ? 44 : 64;
  const dots = reader ? [...outlets, reader] : outlets;
  const mx = METRICS[xKey];
  const my = METRICS[yKey];
  const axes = { x: xKey, y: yKey, left: `← ${mx.low}`, right: `${mx.high} →`, top: `↑ ${my.high}`, bottom: `↓ ${my.low}`, tip: (d) => `${mx.short} ${show(xKey, d[xKey])}${off(xKey, d)} · ${my.short} ${show(yKey, d[yKey])}${off(yKey, d)}` };
  const small = articles.filter((a) => a[xKey] != null && a[yKey] != null);
  const range = ranges([xKey, yKey], [...dots, ...small]);
  const along = ([low, high], v, size) => (((v ?? 0) - low) / (high - low)) * size;
  const x = (v) => PAD + along(range[xKey], v, W - 2 * PAD);
  const y = (v) => H - PAD - along(range[yKey], v, H - 2 * PAD);
  const off = (key, d) => (d.margin?.[key] ? ` ±${show(key, d.margin[key]).replace("+", "")}` : "");
  const all = [...outlets.map((o) => ({ ...o, name: o.outlet })), ...(reader ? [{ ...reader, name: "You", you: true }] : [])];
  // Outlets that share a rounded score would sit on one spot: nudge them apart, then label what fits.
  // Labels go to the outermost dots first, where there is room; the rest are named on hover.
  const at = spread(all.map((d) => ({ x: x(d[axes.x]), y: y(d[axes.y]) })), R * 2 + 3);
  const order = all.map((_, i) => i).sort((a, b) => Math.hypot(at[b].x - W / 2, at[b].y - H / 2) - Math.hypot(at[a].x - W / 2, at[a].y - H / 2));
  const fitted = placeLabels(order.map((i) => ({ ...at[i], text: all[i].name })), 14, 6.4, R + 2, W);
  const names = [];
  order.forEach((i, k) => { names[i] = fitted[k]; });

  const quiet = { fill: "var(--color-text-secondary)", fontSize: 12 };
  const legend = [["Left", LEAN_COLOR.left], ["Centre", LEAN_COLOR.centre], ["Right", LEAN_COLOR.right], ...(reader ? [["You", "var(--color-accent)"]] : [])];
  const gap = Math.min(120, (W - 2 * PAD) / legend.length);
  return (
    <svg ref={box} viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Outlets and you: ${axes.left.slice(2)} to ${axes.right.slice(0, -2)}, ${axes.bottom.slice(2)} to ${axes.top.slice(2)}`} onMouseLeave={() => setHot(null)}>
      {legend.map(([text, fill], i) => (
        <g key={text}>
          <circle cx={PAD + 6 + i * gap} cy={PAD - 30} r="5" fill={fill} />
          <text x={PAD + 17 + i * gap} y={PAD - 26} style={quiet}>{text}</text>
        </g>
      ))}
      <rect x={PAD} y={PAD} width={W - 2 * PAD} height={H - 2 * PAD} fill="var(--color-background-surface)" stroke="var(--color-border)" />
      {ticks(xKey, range[xKey]).map((t) => (
        <g key={t}>
          <line x1={x(t)} y1={PAD} x2={x(t)} y2={H - PAD} stroke="var(--color-border)" strokeDasharray="3 5" />
          <text x={x(t)} y={H - PAD + 18} textAnchor="middle" style={quiet}>{show(xKey, t)}</text>
        </g>
      ))}
      {ticks(yKey, range[yKey]).map((t) => (
        <g key={t}>
          <line x1={PAD} y1={y(t)} x2={W - PAD} y2={y(t)} stroke="var(--color-border)" strokeDasharray="3 5" />
          <text x={PAD - 10} y={y(t) + 4} textAnchor="end" style={quiet}>{show(yKey, t)}</text>
        </g>
      ))}
      {!mx.share && <line x1={x(0)} y1={PAD} x2={x(0)} y2={H - PAD} stroke="var(--color-border-emphasized)" />}
      {!my.share && <line x1={PAD} y1={y(0)} x2={W - PAD} y2={y(0)} stroke="var(--color-border-emphasized)" />}
      <text x={PAD} y={H - PAD + 40} style={quiet}>{axes.left}</text>
      <text x={W - PAD} y={H - PAD + 40} textAnchor="end" style={quiet}>{axes.right}</text>
      <text x={W - PAD} y={PAD - 8} textAnchor="end" style={quiet}>{axes.top}</text>
      <text x={PAD + 10} y={H - PAD - 12} style={quiet}>{axes.bottom}</text>

      <clipPath id="plot"><rect x={PAD} y={PAD} width={W - 2 * PAD} height={H - 2 * PAD} /></clipPath>
      {all.map((d, i) => (isMarginShown || hot === d.name) && d.margin?.[xKey] != null && d.margin?.[yKey] != null && (
        <ellipse key={d.name} cx={at[i].x} cy={at[i].y} rx={along([0, range[xKey][1] - range[xKey][0]], d.margin[xKey], W - 2 * PAD)} ry={along([0, range[yKey][1] - range[yKey][0]], d.margin[yKey], H - 2 * PAD)}
          fill={d.you ? "var(--color-accent)" : LEAN_COLOR[d.lean] || LEAN_COLOR.centre} opacity={hot === d.name ? 0.3 : hot ? 0.02 : 0.07} pointerEvents="none" clipPath="url(#plot)" />
      ))}
      {small.map((a) => (
        <g key={a.url} opacity={hot && hot !== a.url ? 0.3 : 0.85} onMouseEnter={() => setHot(a.url)}>
          <circle cx={x(a[xKey])} cy={y(a[yKey])} r="9" fill="transparent" />
          <circle cx={x(a[xKey])} cy={y(a[yKey])} r="3.5" fill="none" stroke="var(--color-accent)" strokeWidth="1.5" />
        </g>
      ))}
      {all.map((d, i) => {
        const dim = hot && hot !== d.name;
        return (
          <g key={d.name} opacity={dim ? 0.3 : 1} onMouseEnter={() => setHot(d.name)}>
            <circle cx={at[i].x} cy={at[i].y} r={R + 8} fill="transparent" />
            <circle cx={at[i].x} cy={at[i].y} r={d.you ? R + 3 : R} fill={d.you ? "var(--color-accent)" : LEAN_COLOR[d.lean] || LEAN_COLOR.centre} stroke="var(--color-background-surface)" strokeWidth="2" />
            {names[i] && hot !== d.name && (
              <text x={names[i].x} y={names[i].y} textAnchor={names[i].anchor} style={{ fill: "var(--color-text-primary)", fontSize: 12, fontWeight: d.you ? 700 : 400 }}>{d.name}</text>
            )}
          </g>
        );
      })}

      {[...all.map((d, i) => ({ key: d.name, at: at[i], lines: [d.name, axes.tip(d), `${d.scored} of ${d.n} articles showed a lean`] })),
        ...small.map((a) => ({ key: a.url, at: { x: x(a[xKey]), y: y(a[yKey]) }, lines: [(a.title || a.outlet).slice(0, 56), axes.tip(a), `${a.outlet}, an article you read`] }))].map(({ key, at: here, lines }) => {
        if (hot !== key) return null;
        const w = Math.max(...lines.map((l) => l.length)) * 6.6 + 20;
        const left = Math.min(Math.max(here.x - w / 2, 4), W - w - 4);
        const top = here.y - R - 70 < 4 ? here.y + R + 10 : here.y - R - 70;
        return (
          <g key="tip" pointerEvents="none">
            <rect x={left} y={top} width={w} height="60" rx="6" fill="var(--color-background-body)" stroke="var(--color-border-emphasized)" />
            {lines.map((l, k) => (
              <text key={k} x={left + 10} y={top + 19 + k * 16} style={{ fill: k ? "var(--color-text-secondary)" : "var(--color-text-primary)", fontSize: 12, fontWeight: k ? 400 : 700 }}>{l}</text>
            ))}
          </g>
        );
      })}
    </svg>
  );
}
