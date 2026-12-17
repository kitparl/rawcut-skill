import React from 'react';
import type {ElementComponent} from './contract';
import {IconGlyph} from './DotIcon';
import {stack} from '../themes';
import {seeded} from './rand';
import {ramp} from '../timing';

/** People: a queue, a cluster or a grid; one person can be highlighted. People pop in one by one. */
export const Crowd: ElementComponent = ({props, theme, box, el, frame, unit}) => {
  const n = Math.max(1, Math.min(40, Number(props.count ?? 6)));
  const mode = String(props.arrangement ?? 'cluster');
  const hi = props.highlight === undefined ? -1 : Number(props.highlight);
  const labelH = props.label ? 60 * unit : 0;
  const H = box.h - labelH;
  const r = seeded(`${el.id}:crowd`);
  let size: number;
  let spots: {x: number; y: number}[];
  if (mode === 'queue') {
    size = Math.min(H * 0.7, box.w / (n * 0.75));
    spots = Array.from({length: n}, (_, i) => ({x: box.w / 2 + (i - (n - 1) / 2) * size * 0.72, y: H / 2}));
  } else if (mode === 'grid') {
    const cols = Math.ceil(Math.sqrt(n * (box.w / H)));
    const rows = Math.ceil(n / cols);
    size = Math.min(box.w / cols, H / rows) * 0.8;
    spots = Array.from({length: n}, (_, i) => ({x: (box.w / cols) * ((i % cols) + 0.5), y: (H / rows) * (Math.floor(i / cols) + 0.5)}));
  } else {
    size = Math.min(H, box.w) / Math.max(2.2, Math.sqrt(n) * 1.25);
    spots = Array.from({length: n}, () => ({x: box.w * (0.15 + 0.7 * r()), y: H * (0.2 + 0.6 * r())}));
  }
  return (
    <div style={{width: '100%', height: '100%', position: 'relative'}}>
      {spots.map((s, i) => {
        const t = ramp(frame, el.inF + i * 2, 6);
        const isHi = i === hi;
        const col = isHi ? theme.accent : theme.name === 'mono-dot' ? theme.fg : `${theme.fg}`;
        return (
          <div key={i} style={{position: 'absolute', left: s.x - size / 2, top: s.y - size / 2, width: size, height: size,
            opacity: t * (isHi || hi < 0 ? 1 : 0.55), transform: `translateY(${(1 - t) * 10 * unit}px) scale(${isHi ? 1.15 : 1})`}}>
            <IconGlyph name="user" size={size} color={col} theme={theme} />
          </div>
        );
      })}
      {props.label ? (
        <div style={{position: 'absolute', left: 0, right: 0, top: Math.min(H, Math.max(...spots.map((s) => s.y)) + size / 2 + 8 * unit),
          height: labelH, display: 'flex', alignItems: 'center',
          justifyContent: 'center', fontFamily: stack(theme, 'mono'), fontSize: 28 * unit, color: theme.fg, letterSpacing: 2 * unit,
          textTransform: 'uppercase'}}>{String(props.label)}</div>
      ) : null}
    </div>
  );
};
