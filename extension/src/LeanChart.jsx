// Outlets and the reader on two axes (AXES says which). Plain SVG; colours are Astryx tokens.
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

// The two charts. `loaded`: left-right lean against how much loaded wording the writing has (defacto's own
// model); the two say different things, where economic and social lean mostly move together.
export const AXES = {
  loaded: {
    x: "tilt", y: "loaded", isShare: true, left: "← leans left", right: "leans right →", top: "↑ more loaded wording", bottom: "↓ plainer wording",
    about: "Across: how far an outlet's recent articles lean, estimated by Claude from the text with outlet names hidden. Up: the share of its own sentences (quotes left out) that defacto's bias model flags as loaded wording.",
    tip: (d) => `lean ${num(d.tilt)} · ${pct(d.loaded)} of sentences loaded`,
  },
  opinion: {
    x: "tilt", y: "opinion", isShare: true, left: "← leans left", right: "leans right →", top: "↑ more opinion", bottom: "↓ more plain fact",
    about: "Across: how far an outlet's recent articles lean, estimated by Claude from the text with outlet names hidden. Up: the share of its own sentences (quotes left out) that defacto's second model does not label factual.",
    tip: (d) => `lean ${num(d.tilt)} · ${pct(d.opinion)} of sentences not plain fact`,
  },
  compass: {
    x: "economic", y: "social", left: "← economic left", right: "economic right →", top: "↑ socially conservative", bottom: "↓ socially progressive",
    about: "Each dot is the average lean of an outlet's recent articles on two axes, estimated by Claude from the text with outlet names hidden.",
    tip: (d) => `economic ${num(d.economic)} · social ${num(d.social)}`,
  },
};

// Half-width of a lean axis: the data's reach plus a margin, never less than 0.5 of the -2..2 scale.
export const reach = (values) => Math.min(2, Math.max(0.5, ...values.map((v) => Math.abs(v ?? 0))) * 1.2);

export function LeanChart({ outlets, reader, axes = AXES.compass }) {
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
  const share = !!axes.isShare; // the upright axis is a share from 0, not a lean around 0
  const r = reach(dots.flatMap((d) => (share ? [d[axes.x]] : [d[axes.x], d[axes.y]])));
  const top = share ? Math.max(0.1, ...dots.map((d) => d[axes.y] ?? 0)) * 1.15 : r;
  const bottom = share ? 0 : -r;
  const x = (v) => PAD + (((v ?? 0) + r) / (2 * r)) * (W - 2 * PAD);
  const y = (v) => H - PAD - (((v ?? 0) - bottom) / (top - bottom)) * (H - 2 * PAD);
  const all = [...outlets.map((o) => ({ ...o, name: o.outlet })), ...(reader ? [{ ...reader, name: "You", you: true }] : [])];
  // Outlets that share a rounded score would sit on one spot: nudge them apart, then label what fits.
  // Labels go to the outermost dots first, where there is room; the rest are named on hover.
  const at = spread(all.map((d) => ({ x: x(d[axes.x]), y: y(d[axes.y]) })), R * 2 + 3);
  const order = all.map((_, i) => i).sort((a, b) => Math.hypot(at[b].x - W / 2, at[b].y - H / 2) - Math.hypot(at[a].x - W / 2, at[a].y - H / 2));
  const fitted = placeLabels(order.map((i) => ({ ...at[i], text: all[i].name })), 14, 6.4, R + 2, W);
  const names = [];
  order.forEach((i, k) => { names[i] = fitted[k]; });

  const quiet = { fill: "var(--color-text-secondary)", fontSize: 12 };
  const ticks = [-2, -1, 1, 2].filter((t) => Math.abs(t) < r);
  const step = top > 0.4 ? 0.1 : top > 0.16 ? 0.05 : 0.02;
  const yTicks = share ? Array.from({ length: Math.floor(top / step) }, (_, i) => (i + 1) * step) : ticks;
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
      {ticks.map((t) => (
        <g key={t}>
          <line x1={x(t)} y1={PAD} x2={x(t)} y2={H - PAD} stroke="var(--color-border)" strokeDasharray="3 5" />
          <text x={x(t)} y={H - PAD + 18} textAnchor="middle" style={quiet}>{num(t)}</text>
        </g>
      ))}
      {yTicks.map((t) => (
        <g key={t}>
          <line x1={PAD} y1={y(t)} x2={W - PAD} y2={y(t)} stroke="var(--color-border)" strokeDasharray="3 5" />
          <text x={PAD - 10} y={y(t) + 4} textAnchor="end" style={quiet}>{share ? pct(t) : num(t)}</text>
        </g>
      ))}
      <line x1={x(0)} y1={PAD} x2={x(0)} y2={H - PAD} stroke="var(--color-border-emphasized)" />
      {!share && <line x1={PAD} y1={y(0)} x2={W - PAD} y2={y(0)} stroke="var(--color-border-emphasized)" />}
      <text x={PAD} y={H - PAD + 40} style={quiet}>{axes.left}</text>
      <text x={W - PAD} y={H - PAD + 40} textAnchor="end" style={quiet}>{axes.right}</text>
      <text x={W - PAD} y={PAD - 8} textAnchor="end" style={quiet}>{axes.top}</text>
      <text x={PAD + 10} y={H - PAD - 12} style={quiet}>{axes.bottom}</text>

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

      {all.map((d, i) => {
        if (hot !== d.name) return null;
        const lines = [d.name, axes.tip(d), `${d.scored} of ${d.n} articles showed a lean`];
        const w = Math.max(...lines.map((l) => l.length)) * 6.6 + 20;
        const left = Math.min(Math.max(at[i].x - w / 2, 4), W - w - 4);
        const top = at[i].y - R - 70 < 4 ? at[i].y + R + 10 : at[i].y - R - 70;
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
