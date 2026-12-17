import React, {useMemo} from 'react';
import type {ElementComponent} from './contract';
import {seeded} from './rand';

/** Full-box weather layer: rain streaks, snow flakes, drifting fog, sun glow, wind lines. Frame-driven + seeded. */
export const Weather: ElementComponent = ({props, theme, box, el, frame, fps, unit}) => {
  const kind = String(props.kind ?? 'rain');
  const k = Math.max(0, Math.min(1, Number(props.intensity ?? 0.6)));
  const t = (frame - el.inF) / fps;
  const col = theme.name === 'neon-hud' ? theme.accent : theme.fg;
  const parts = useMemo(() => {
    const r = seeded(`${el.id}:${kind}`);
    const n = Math.round((kind === 'rain' ? 140 : kind === 'snow' ? 90 : kind === 'wind' ? 26 : 8) * (0.4 + k));
    return Array.from({length: n}, () => ({x: r(), y: r(), s: 0.6 + r() * 0.8, p: r()}));
  }, [el.id, kind, k]);
  const W = box.w, H = box.h;
  if (kind === 'sun') {
    const pulse = 0.85 + 0.15 * Math.sin(t * 1.3);
    return (
      <div style={{width: '100%', height: '100%', position: 'relative', overflow: 'hidden'}}>
        <div style={{position: 'absolute', right: W * 0.08, top: H * 0.06, width: W * 0.28, height: W * 0.28, borderRadius: 999,
          background: `radial-gradient(circle, #FFD76A ${20 * pulse}%, #FFB34755 45%, transparent 70%)`, opacity: 0.4 + 0.5 * k}} />
      </div>
    );
  }
  if (kind === 'fog') {
    return (
      <div style={{width: '100%', height: '100%', position: 'relative', overflow: 'hidden'}}>
        {parts.map((p, i) => {
          const x = ((p.x + t * 0.02 * p.s) % 1.4) - 0.2;
          return <div key={i} style={{position: 'absolute', left: x * W, top: p.y * H, width: W * 0.7, height: H * 0.22,
            borderRadius: 999, background: `radial-gradient(ellipse, ${theme.fg}${Math.round(18 + 30 * k).toString(16)} 0%, transparent 70%)`}} />;
        })}
      </div>
    );
  }
  return (
    <svg width={W} height={H} style={{overflow: 'hidden', display: 'block'}}>
      {parts.map((p, i) => {
        if (kind === 'rain') {
          const len = (28 + 30 * p.s) * unit, vy = H * 1.6 * p.s;
          const y = ((p.y * (H + len) + t * vy) % (H + len)) - len;
          const x = p.x * W + y * 0.12;
          return <line key={i} x1={x} y1={y} x2={x + len * 0.12} y2={y + len} stroke={col} strokeOpacity={0.18 + 0.3 * p.p}
            strokeWidth={1.6 * unit} strokeLinecap="round" />;
        }
        if (kind === 'snow') {
          const y = ((p.y * (H + 20) + t * H * 0.12 * p.s) % (H + 20)) - 10;
          const x = p.x * W + Math.sin(t * 1.2 + p.p * 6.28) * 14 * unit;
          return <circle key={i} cx={x} cy={y} r={(2.5 + 3 * p.s) * unit} fill={theme.fg} fillOpacity={0.35 + 0.4 * p.p} />;
        }
        const x = ((p.x + t * 0.5 * p.s) % 1.3 - 0.15) * W;          // wind gusts
        const y = p.y * H + Math.sin(t * 2 + p.p * 6) * 10 * unit;
        return <path key={i} d={`M ${x} ${y} q ${60 * unit} ${-12 * unit} ${120 * unit} 0 t ${90 * unit} ${6 * unit}`}
          fill="none" stroke={col} strokeOpacity={0.15 + 0.25 * p.p} strokeWidth={2 * unit} strokeLinecap="round" />;
      })}
    </svg>
  );
};
