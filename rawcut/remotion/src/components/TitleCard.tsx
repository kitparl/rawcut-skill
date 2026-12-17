import React from 'react';
import type {ElementComponent} from './contract';
import {stack, stateColor} from '../themes';
import {ramp} from '../timing';
import {textGlow} from './ui';

/** Giant one-idea title ("RACE CONDITION"): auto-fits the box width, state-colored, entrance styled by the type pack. */
export const TitleCard: ElementComponent = ({props, theme, box, el, frame, unit, fps}) => {
  const text = String(props.text ?? '');
  const sub = props.sub ? String(props.sub) : '';
  const pack = theme.pack;
  const lines = text.split(/\s+/).length > 2 && text.length > 12 ? splitTwo(text) : [text];
  const longest = Math.max(...lines.map((l) => l.length));
  const size = Math.min(box.h * (sub ? 0.36 : 0.42) / lines.length, box.w / (longest * pack.charW));
  const st = el.state ?? 'neutral';
  const col = st === 'neutral' ? (theme.name === 'mono-dot' ? theme.fg : theme.accent) : stateColor(theme, st);
  const bar = ramp(frame, el.inF + 4, 14);
  const k = fps / 30;
  let wi = 0;   // running word index across lines (for the stagger)
  const word = (w: string, key: number) => {
    const i = wi++;
    let style: React.CSSProperties = {display: 'inline-block'};
    if (el.enter === 'none') {
      // `enter: none` = a hard cut on the spoken word: fully visible on its frame (word sync), no pack entrance
    } else if (pack.title === 'slam-stagger') {
      // the first word is on screen from its own frame (a title must read the frame after its word is said)
      const r = ramp(frame, el.inF + i * 3 * k, 5 * k), from = i === 0 ? 1.15 : 1.35;
      style = {...style, opacity: frame >= el.inF + i * 3 * k ? 1 : 0, transform: `scale(${from - (from - 1) * r})`};
    } else if (pack.title === 'slide-blur') {
      // readable within 4 frames of its word (opacity), the slide/blur settle over 8
      const s0 = el.inF + i * 2 * k, o = frame >= s0 ? 0.6 + 0.4 * ramp(frame, s0, 4 * k) : 0, r = ramp(frame, s0, 8 * k);
      style = {...style, opacity: o, transform: `translateY(${30 * unit * (1 - r)}px)`, filter: `blur(${6 * unit * (1 - r)}px)`};
    } else if (pack.title === 'fade-track') {
      const o = frame >= el.inF ? 0.6 + 0.4 * ramp(frame, el.inF, 4 * k) : 0, r = ramp(frame, el.inF, 12 * k);
      style = {...style, opacity: o, letterSpacing: `${0.12 - 0.14 * r}em`};
    } else {
      const r = ramp(frame, el.inF, 4 * k);
      style = {...style, transform: `scale(${1.5 - 0.5 * r})`};
    }
    return <span key={key} style={style}>{w}</span>;
  };
  const flash = pack.title === 'slam-flash' && el.enter !== 'none' ? 0.6 * (1 - ramp(frame, el.inF, 6 * k)) : 0;
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center',
      justifyContent: 'center', textAlign: 'center', position: 'relative'}}>
      {lines.map((l, i) => (
        <div key={i} style={{fontFamily: stack(theme, 'display'), fontWeight: Math.min(900, theme.displayWeight + (pack.name === 'clean-creator' ? 100 : 0)),
          fontSize: size, lineHeight: 0.98, letterSpacing: -size * 0.03, color: col,
          textTransform: pack.uppercase || theme.name === 'neon-hud' ? 'uppercase' : 'none', textShadow: textGlow(theme, col, 22),
          fontStyle: pack.name === 'editorial' ? 'italic' : 'normal', whiteSpace: 'nowrap'}}>
          {l.split(/\s+/).flatMap((w, j) => (j ? [' ', word(w, j)] : [word(w, j)]))}
        </div>
      ))}
      <div style={{width: `${30 * bar}%`, height: 4 * unit, marginTop: 22 * unit, backgroundColor: col, opacity: 0.8,
        borderRadius: 4, boxShadow: textGlow(theme, col, 8)}} />
      {sub ? (
        <div style={{marginTop: 22 * unit, fontFamily: stack(theme, 'mono'), fontSize: 26 * unit, letterSpacing: 26 * unit * 0.18,
          color: theme.muted, textTransform: 'uppercase'}}>{sub}</div>
      ) : null}
      {flash > 0 ? <div style={{position: 'absolute', inset: 0, backgroundColor: '#FFF', opacity: flash}} /> : null}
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
