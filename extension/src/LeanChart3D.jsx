// Dots (outlets, or the articles a reader opened) and the reader in three dimensions: `x` across, `y` up, `z` in depth, each any of METRICS.
// Plain SVG with a hand-rolled perspective. It opens seen from above and tips down while the dots rise from
// the floor, turns slowly until touched, and a drag turns it and lets it coast. Dots fly when an axis changes.
import { useEffect, useRef, useState } from "react";
import { LEAN_COLOR, METRICS, ranges, show, ticks } from "./LeanChart.jsx";

const CAMERA = 4.5; // distance of the eye from the middle of the cube, in cube units (the cube is -1..1)
const REST = 0.38; // the pitch it settles at
const COLOR = { ...LEAN_COLOR, you: "var(--color-accent)" };
const CORNERS = [-1, 1].flatMap((a) => [-1, 1].flatMap((b) => [-1, 1].map((c) => [a, b, c])));
const EDGES = CORNERS.flatMap((p, i) => CORNERS.slice(i + 1).filter((q) => p.filter((v, k) => v !== q[k]).length === 1).map((q) => [p, q]));
const still = () => !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const clamp = (v, low, high) => Math.min(high, Math.max(low, v));

// A dot is named by `outlet`; `id` tells dots with the same name apart, and `title` leads the box when one is pointed at.
// `isNamed` false labels only the reader: many articles share an outlet, so outlet names on every dot read as noise.
export function LeanChart3D({ outlets, reader, x, y, z, label = "Outlets and you", isNamed = true }) {
  const box = useRef(null);
  // Everything the animation moves lives here, not in state: one frame loop reads and writes it, then redraws.
  const view = useRef({ yaw: -0.6, pitch: still() ? REST : 1.25, coast: 0, spin: !still(), intro: true, drag: null, at: {}, goal: {}, hot: null });
  const [, redraw] = useState(0);
  const [W, setW] = useState(960);
  const [hot, setHot] = useState(null);
  const v = view.current;
  v.hot = hot;

  const all = [...outlets.map((o) => ({ ...o, name: o.outlet, id: o.id ?? o.outlet, tone: o.lean in LEAN_COLOR ? o.lean : "centre" })), ...(reader ? [{ ...reader, name: "You", id: "You", tone: "you" }] : [])];
  const range = ranges([x, y, z], all);
  const unit = (key, value) => ((value - range[key][0]) / (range[key][1] - range[key][0])) * 2 - 1;
  v.goal = Object.fromEntries(all.map((d) => [d.id, [unit(x, d[x]), unit(y, d[y]), unit(z, d[z])]]));

  useEffect(() => {
    const watch = new ResizeObserver(([e]) => setW(Math.max(320, Math.round(e.contentRect.width))));
    watch.observe(box.current);
    const ease = still() ? 1 : 0.09;
    // ponytail: the loop runs every frame while the chart is on screen, even at rest; stop it when idle if it ever costs battery.
    let frame = requestAnimationFrame(function step() {
      if (!v.drag) {
        v.yaw += v.coast + (v.spin && !v.hot ? 0.003 : 0);
        v.coast *= 0.94;
        if (v.intro) v.pitch += (REST - v.pitch) * 0.04;
      }
      for (const [name, to] of Object.entries(v.goal)) {
        const now = v.at[name] || (v.at[name] = [to[0], -1, to[2]]); // a new dot starts on the floor
        to.forEach((t, i) => { now[i] += (t - now[i]) * ease; });
      }
      redraw((n) => n + 1);
      frame = requestAnimationFrame(step);
    });
    return () => { watch.disconnect(); cancelAnimationFrame(frame); };
  }, [v]);

  const H = Math.round(W < 600 ? W * 1.05 : W * 0.62);
  const S = Math.min(W, H) * 0.27;
  // A point in the cube to the screen: turn about the upright axis, tip towards the eye, then shrink with distance.
  const at = (px, py, pz) => {
    const side = px * Math.cos(v.yaw) - pz * Math.sin(v.yaw);
    const depth = px * Math.sin(v.yaw) + pz * Math.cos(v.yaw);
    const up = py * Math.cos(v.pitch) - depth * Math.sin(v.pitch);
    const near = depth * Math.cos(v.pitch) + py * Math.sin(v.pitch);
    const k = CAMERA / (CAMERA - near);
    return { x: W / 2 + side * k * S, y: H / 2 - 6 - up * k * S, near, k };
  };
  const line = (a, b) => { const p = at(...a); const q = at(...b); return { x1: p.x, y1: p.y, x2: q.x, y2: q.y }; };
  const dots = all
    .map((d) => { const c = v.at[d.id] || [v.goal[d.id][0], -1, v.goal[d.id][2]]; return { d, p: at(...c), foot: at(c[0], -1, c[2]) }; })
    .sort((a, b) => a.p.near - b.p.near); // far dots first, so near ones draw over them
  // Named without hovering: the reader, the five highest and the two furthest apart across.
  const by = (key) => [...all].sort((a, b) => b[key] - a[key]);
  const named = new Set(isNamed ? ["You", ...by(y).slice(0, 5).map((d) => d.id), by(x)[0]?.id, by(x).at(-1)?.id] : ["You"]);
  // The upright scale stands on the floor corner furthest from the eye.
  const back = [[-1, -1], [1, -1], [1, 1], [-1, 1]].sort((a, b) => at(a[0], 0, a[1]).near - at(b[0], 0, b[1]).near)[0];
  const quiet = { fill: "var(--color-text-secondary)", fontSize: 12 };
  const grid = (key) => [...ticks(key, range[key]).map((t) => unit(key, t)), ...(METRICS[key].share ? [] : [0])];
  const ends = [
    [at(-1.2, -1, 0), `← ${METRICS[x].low}`], [at(1.2, -1, 0), `${METRICS[x].high} →`],
    [at(0, -1, -1.2), METRICS[z].low], [at(0, -1, 1.2), METRICS[z].high],
    [at(back[0], 1.14, back[1]), `↑ ${METRICS[y].high}`],
  ];
  const legend = [["Left", COLOR.left], ["Centre", COLOR.centre], ["Right", COLOR.right], ...(reader ? [["You", COLOR.you]] : [])];
  const tip = dots.find(({ d }) => d.id === hot);

  return (
    <svg ref={box} viewBox={`0 0 ${W} ${H}`} width="100%" role="img" style={{ touchAction: "pan-y", cursor: "grab", userSelect: "none" }}
      aria-label={`${label} in three dimensions: ${METRICS[x].label}, ${METRICS[y].label} and ${METRICS[z].label}`}
      onPointerDown={(e) => { Object.assign(v, { spin: false, intro: false, coast: 0, drag: { x: e.clientX, y: e.clientY } }); e.currentTarget.setPointerCapture(e.pointerId); }}
      onPointerMove={(e) => {
        if (!v.drag) return;
        v.coast = (e.clientX - v.drag.x) * 0.008;
        v.yaw += v.coast;
        v.pitch = clamp(v.pitch + (e.clientY - v.drag.y) * 0.005, 0.05, 1.35);
        v.drag = { x: e.clientX, y: e.clientY };
      }}
      onPointerUp={() => { v.drag = null; }} onPointerCancel={() => { v.drag = null; }} onPointerLeave={() => setHot(null)}>
      <defs>
        {Object.entries(COLOR).map(([tone, color]) => (
          <radialGradient key={tone} id={`glow-${tone}`}>
            <stop offset="0" style={{ stopColor: color, stopOpacity: 0.5 }} />
            <stop offset="1" style={{ stopColor: color, stopOpacity: 0 }} />
          </radialGradient>
        ))}
      </defs>
      {legend.map(([text, fill], i) => (
        <g key={text}>
          <circle cx={14 + i * 78} cy="14" r="5" fill={fill} />
          <text x={25 + i * 78} y="18" style={quiet}>{text}</text>
        </g>
      ))}
      <path d={`${[[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b], i) => { const p = at(a, -1, b); return `${i ? "L" : "M"}${p.x} ${p.y}`; }).join(" ")} Z`} fill="var(--color-background-surface)" />
      {EDGES.map(([a, b]) => <line key={`${a}${b}`} {...line(a, b)} stroke="var(--color-border)" strokeOpacity={a[1] === -1 && b[1] === -1 ? 1 : 0.45} />)}
      {grid(x).map((t) => <line key={`x${t}`} {...line([t, -1, -1], [t, -1, 1])} stroke={t ? "var(--color-border)" : "var(--color-border-emphasized)"} strokeDasharray={t ? "3 5" : undefined} />)}
      {grid(z).map((t) => <line key={`z${t}`} {...line([-1, -1, t], [1, -1, t])} stroke={t ? "var(--color-border)" : "var(--color-border-emphasized)"} strokeDasharray={t ? "3 5" : undefined} />)}
      {ticks(y, range[y]).map((t) => { const p = at(back[0], unit(y, t), back[1]); return <text key={`y${t}`} x={p.x - 6} y={p.y + 4} textAnchor="end" style={{ ...quiet, fontSize: 11 }}>{show(y, t)}</text>; })}
      {ends.map(([p, text]) => <text key={text} x={clamp(p.x, 70, W - 70)} y={p.y + 4} textAnchor="middle" style={quiet}>{text}</text>)}

      {dots.map(({ d, p, foot }) => {
        const fog = clamp(0.5 + (0.5 * (p.near + 1.5)) / 3, 0.5, 1); // far dots fade
        const size = (d.tone === "you" ? 9 : 6.5) * p.k;
        return (
          <g key={d.id} opacity={fog * (hot && hot !== d.id ? 0.25 : 1)} onPointerEnter={() => setHot(d.id)}>
            <ellipse cx={foot.x} cy={foot.y} rx={size} ry={size * Math.sin(v.pitch)} fill={COLOR[d.tone]} opacity="0.3" />
            <line x1={foot.x} y1={foot.y} x2={p.x} y2={p.y} stroke={COLOR[d.tone]} strokeOpacity="0.45" />
            <circle cx={p.x} cy={p.y} r={size * 3} fill={`url(#glow-${d.tone})`} />
            <circle cx={p.x} cy={p.y} r={size} fill={COLOR[d.tone]} stroke="var(--color-background-surface)" strokeWidth="1.5" />
            {named.has(d.id) && hot !== d.id && (
              <text x={p.x + size + 5} y={p.y + 4} style={{ fill: "var(--color-text-primary)", fontSize: 12, fontWeight: d.tone === "you" ? 700 : 400 }}>{d.name}</text>
            )}
          </g>
        );
      })}

      {tip && (() => {
        const cut = (t) => (t.length > 56 ? `${t.slice(0, 55)}…` : t);
        const lines = [...(tip.d.title ? [cut(tip.d.title), tip.d.name] : [tip.d.name]), [x, z].map((key) => `${METRICS[key].short} ${show(key, tip.d[key])}`).join(" · "), `${METRICS[y].short} ${show(y, tip.d[y])}`];
        const w = Math.max(...lines.map((l) => l.length)) * 6.6 + 20;
        const left = clamp(tip.p.x - w / 2, 4, W - w - 4);
        const top = tip.p.y - 84 < 4 ? tip.p.y + 18 : tip.p.y - 84;
        return (
          <g pointerEvents="none">
            <rect x={left} y={top} width={w} height={12 + lines.length * 16} rx="6" fill="var(--color-background-body)" stroke="var(--color-border-emphasized)" />
            {lines.map((l, k) => <text key={k} x={left + 10} y={top + 19 + k * 16} style={{ fill: k ? "var(--color-text-secondary)" : "var(--color-text-primary)", fontSize: 12, fontWeight: k ? 400 : 700 }}>{l}</text>)}
          </g>
        );
      })()}
    </svg>
  );
}
