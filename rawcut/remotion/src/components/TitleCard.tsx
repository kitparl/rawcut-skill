import React from 'react';
import type {ElementComponent} from './contract';
import {stack, stateColor} from '../themes';
import {ramp} from '../timing';
import {textGlow} from './ui';

/** Giant one-idea title ("RACE CONDITION"): auto-fits the box width, state-colored, neon glow on neon-hud. */
export const TitleCard: ElementComponent = ({props, theme, box, el, frame, unit}) => {
  const text = String(props.text ?? '');
  const sub = props.sub ? String(props.sub) : '';
  const lines = text.split(/\s+/).length > 2 && text.length > 12 ? splitTwo(text) : [text];
  const longest = Math.max(...lines.map((l) => l.length));
  const size = Math.min(box.h * (sub ? 0.36 : 0.42) / lines.length, box.w / (longest * 0.6));
  const st = el.state ?? 'neutral';
  const col = st === 'neutral' ? (theme.name === 'mono-dot' ? theme.fg : theme.accent) : stateColor(theme, st);
  const bar = ramp(frame, el.inF + 4, 14);
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center',
      justifyContent: 'center', textAlign: 'center'}}>
      {lines.map((l, i) => (
        <div key={i} style={{fontFamily: stack(theme, 'display'), fontWeight: theme.displayWeight + 100 > 900 ? 900 : theme.displayWeight + 100,
          fontSize: size, lineHeight: 0.98, letterSpacing: -size * 0.03, color: col, textTransform: theme.name === 'neon-hud' ? 'uppercase' : 'none',
          textShadow: textGlow(theme, col, 22)}}>{l}</div>
      ))}
      <div style={{width: `${30 * bar}%`, height: 4 * unit, marginTop: 22 * unit, backgroundColor: col, opacity: 0.8,
        borderRadius: 4, boxShadow: textGlow(theme, col, 8)}} />
      {sub ? (
        <div style={{marginTop: 22 * unit, fontFamily: stack(theme, 'mono'), fontSize: 26 * unit, letterSpacing: 26 * unit * 0.18,
          color: theme.muted, textTransform: 'uppercase'}}>{sub}</div>
      ) : null}
    </div>
  );
};

const splitTwo = (t: string): string[] => {
  const w = t.split(/\s+/);
  let best = 1, diff = Infinity;
  for (let k = 1; k < w.length; k++) {
    const d = Math.abs(w.slice(0, k).join(' ').length - w.slice(k).join(' ').length);
    if (d < diff) { diff = d; best = k; }
  }
  return [w.slice(0, best).join(' '), w.slice(best).join(' ')];
};
