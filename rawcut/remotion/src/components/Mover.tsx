import React from 'react';
import type {ElementComponent} from './contract';
import {IconGlyph} from './DotIcon';
import {glow, stack} from '../themes';

/** A vehicle (or walker) travelling a polyline path inside its box; optional fading trail and label. */
export const Mover: ElementComponent = ({props, theme, box, el, frame, fps, unit}) => {
  const path = ((props.path as [number, number][]) ?? [[0, 0.5], [1, 0.5]]).map(([x, y]) => [x * box.w, y * box.h]);
  const speed = Number(props.speed ?? 1);
  const segs = path.slice(1).map((p, i) => Math.hypot(p[0] - path[i][0], p[1] - path[i][1]));
  const total = segs.reduce((a, b) => a + b, 0) || 1;
  const travel = (3 * fps) / speed;                     // speed 1 = whole path in 3 s
  let u = (frame - el.inF) / travel;
  u = props.loop ? ((u % 1) + 1) % 1 : Math.min(1, Math.max(0, u));
  const at = (q: number) => {
    let d = q * total;
    for (let i = 0; i < segs.length; i++) {
      if (d <= segs[i] || i === segs.length - 1) {
        const f = segs[i] ? Math.min(1, d / segs[i]) : 0;
        return {x: path[i][0] + (path[i + 1][0] - path[i][0]) * f, y: path[i][1] + (path[i + 1][1] - path[i][1]) * f,
          dx: path[i + 1][0] - path[i][0]};
      }
      d -= segs[i];
    }
    return {x: path[0][0], y: path[0][1], dx: 1};
  };
  const pos = at(u);
  const size = Math.min(box.h * 0.6, 230 * unit);
  const col = theme.name === 'mono-dot' ? theme.fg : theme.accent;
  const name = String(props.vehicle ?? 'car');
  const bob = name === 'walker' ? Math.sin(frame * 0.6) * 4 * unit : Math.sin(frame * 0.9) * 1.2 * unit;
  const trail = props.trail ? Array.from({length: 10}, (_, i) => at(Math.max(0, u - (i + 1) * 0.025))) : [];
  return (
    <div style={{width: '100%', height: '100%', position: 'relative'}}>
      <svg width={box.w} height={box.h} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
        <polyline points={path.map((p) => p.join(',')).join(' ')} fill="none" stroke={theme.muted} strokeOpacity={0.35}
          strokeWidth={2 * unit} strokeDasharray={`${8 * unit} ${10 * unit}`} />
        {trail.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r={(6 - i * 0.45) * unit} fill={col} fillOpacity={0.35 - i * 0.03} />)}
      </svg>
      <div style={{position: 'absolute', left: pos.x - size / 2, top: pos.y - size / 2 + bob, width: size, height: size,
        transform: pos.dx < 0 ? 'scaleX(-1)' : 'none', filter: theme.glow > 0 ? `drop-shadow(0 0 ${10 * unit}px ${theme.accent}88)` : 'none'}}>
        <IconGlyph name={name} size={size} color={col} theme={theme} />
      </div>
      {props.label ? (
        <div style={{position: 'absolute', left: pos.x - 150 * unit, top: pos.y + size / 2 + 6 * unit, width: 300 * unit,
          textAlign: 'center', fontFamily: stack(theme, 'mono'), fontSize: 28 * unit, color: theme.fg,
          textShadow: glow(theme, theme.accent, 6)}}>{String(props.label)}</div>
      ) : null}
    </div>
  );
};
