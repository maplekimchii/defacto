// Outlets and the reader in three dimensions: economic lean across, social lean in depth, loaded wording up.
// Plain SVG with a hand-rolled projection; it turns slowly until touched, then a sideways drag turns it.
import { useEffect, useRef, useState } from "react";
import { LEAN_COLOR, reach } from "./LeanChart.jsx";

const pct = (v) => `${Math.round(v * 100)}%`;
const num = (v) => `${v > 0 ? "+" : ""}${v}`;
const FLOOR = [[-1, -1], [1, -1], [1, 1], [-1, 1]];

export function LeanChart3D({ outlets, reader }) {
  const box = useRef(null);
  const drag = useRef(null);
  const [W, setW] = useState(960);
  const [yaw, setYaw] = useState(-0.6);
  const [pitch, setPitch] = useState(0.35);
  const [spin, setSpin] = useState(() => !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
  const [hot, setHot] = useState(null);
  useEffect(() => {
    const watch = new ResizeObserver(([e]) => setW(Math.max(320, Math.round(e.contentRect.width))));
    watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  useEffect(() => {
    if (!spin || hot) return undefined;
    let frame = requestAnimationFrame(function turn() { setYaw((a) => a + 0.003); frame = requestAnimationFrame(turn); });
    return () => cancelAnimationFrame(frame);
  }, [spin, hot]);

  const H = Math.round(W < 600 ? W : W * 0.6);
  const S = Math.min(W, H) * 0.34;
  const all = [...outlets.map((o) => ({ ...o, name: o.outlet })), ...(reader ? [{ ...reader, name: "You", you: true }] : [])];
  const r = reach(all.flatMap((d) => [d.economic, d.social]));
  const top = Math.max(0.1, ...all.map((d) => d.loaded)) * 1.1;
  // A point in the -1..1 cube to the screen: turn about the upright axis, then tip towards the viewer.
  const at = (x, y, z) => {
    const side = x * Math.cos(yaw) - z * Math.sin(yaw);
    const depth = x * Math.sin(yaw) + z * Math.cos(yaw);
    return { x: W / 2 + side * S, y: H / 2 + 10 - (y * Math.cos(pitch) - depth * Math.sin(pitch)) * S, depth };
  };
  const path = (points) => points.map((p, i) => `${i ? "L" : "M"}${p.x} ${p.y}`).join(" ");
  const dots = all
    .map((d) => ({ d, p: at(d.economic / r, (d.loaded / top) * 2 - 1, d.social / r), foot: at(d.economic / r, -1, d.social / r) }))
    .sort((a, b) => b.p.depth - a.p.depth); // far dots first, so near ones draw over them
  const quiet = { fill: "var(--color-text-secondary)", fontSize: 12 };
  const ends = [
    [at(-1.12, -1, 0), "economic left"], [at(1.12, -1, 0), "economic right"],
    [at(0, -1, -1.12), "socially progressive"], [at(0, -1, 1.12), "socially conservative"],
    [at(0, 1.1, 0), "↑ more loaded wording"],
  ];
  const tip = dots.find(({ d }) => d.name === hot);

  return (
    <svg ref={box} viewBox={`0 0 ${W} ${H}`} width="100%" role="img" style={{ touchAction: "pan-y", cursor: "grab", userSelect: "none" }}
      aria-label="Outlets and you in three dimensions: economic lean, social lean and loaded wording"
      onPointerDown={(e) => { setSpin(false); drag.current = { x: e.clientX, y: e.clientY }; e.currentTarget.setPointerCapture(e.pointerId); }}
      onPointerMove={(e) => {
        if (!drag.current) return;
        setYaw((a) => a + (e.clientX - drag.current.x) * 0.008);
        setPitch((a) => Math.min(1.3, Math.max(0.05, a + (e.clientY - drag.current.y) * 0.005)));
        drag.current = { x: e.clientX, y: e.clientY };
      }}
      onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }} onPointerLeave={() => setHot(null)}>
      <path d={`${path(FLOOR.map(([x, z]) => at(x, -1, z)))} Z`} fill="var(--color-background-surface)" stroke="var(--color-border)" />
      <path d={path([at(-1, -1, 0), at(1, -1, 0)])} stroke="var(--color-border-emphasized)" />
      <path d={path([at(0, -1, -1), at(0, -1, 1)])} stroke="var(--color-border-emphasized)" />
      <path d={path([at(0, -1, 0), at(0, 1, 0)])} stroke="var(--color-border-emphasized)" strokeDasharray="3 5" />
      {ends.map(([p, text]) => <text key={text} x={p.x} y={p.y + 4} textAnchor="middle" style={quiet}>{text}</text>)}
      {dots.map(({ d, p, foot }) => (
        <g key={d.name} opacity={hot && hot !== d.name ? 0.3 : 1} onPointerEnter={() => setHot(d.name)}>
          <line x1={foot.x} y1={foot.y} x2={p.x} y2={p.y} stroke="var(--color-border-emphasized)" />
          <circle cx={foot.x} cy={foot.y} r="2" fill="var(--color-border-emphasized)" />
          <circle cx={p.x} cy={p.y} r="15" fill="transparent" />
          <circle cx={p.x} cy={p.y} r={(d.you ? 10 : 7) * (1 - p.depth * 0.18)} fill={d.you ? "var(--color-accent)" : LEAN_COLOR[d.lean] || LEAN_COLOR.centre} stroke="var(--color-background-surface)" strokeWidth="2" />
          {d.you && hot !== "You" && <text x={p.x + 14} y={p.y + 4} style={{ fill: "var(--color-text-primary)", fontSize: 12, fontWeight: 700 }}>You</text>}
        </g>
      ))}
      {tip && (() => {
        const lines = [tip.d.name, `economic ${num(tip.d.economic)} · social ${num(tip.d.social)}`, `${pct(tip.d.loaded)} of sentences loaded`];
        const w = Math.max(...lines.map((l) => l.length)) * 6.6 + 20;
        const left = Math.min(Math.max(tip.p.x - w / 2, 4), W - w - 4);
        const y = tip.p.y - 80 < 4 ? tip.p.y + 16 : tip.p.y - 80;
        return (
          <g pointerEvents="none">
            <rect x={left} y={y} width={w} height="60" rx="6" fill="var(--color-background-body)" stroke="var(--color-border-emphasized)" />
            {lines.map((l, k) => <text key={k} x={left + 10} y={y + 19 + k * 16} style={{ fill: k ? "var(--color-text-secondary)" : "var(--color-text-primary)", fontSize: 12, fontWeight: k ? 400 : 700 }}>{l}</text>)}
          </g>
        );
      })()}
    </svg>
  );
}
