import React from 'react';
import type {ElementComponent} from './contract';
import {stack, stateColor} from '../themes';
import {ramp} from '../timing';

/** Giant one-idea title ("RACE CONDITION"): auto-fits the box width, state-colored, entrance styled by the type pack. */
export const TitleCard: ElementComponent = ({props, theme, box, el, frame, unit, fps}) => {
  const text = String(props.text ?? '');
  const sub = props.sub ? String(props.sub) : '';
  const pack = theme.pack;
  const split = box.h >= box.w * 0.45 && text.length > 10 && /\s/.test(text) && !/\s[+=×÷−-]\s/.test(text);
  const lines = split ? splitTwo(text.trim()) : [text];
  const maxSize = box.h * (sub ? 0.66 : 0.84) / lines.length;
  const col = stateColor(theme, el.state ?? 'neutral');
  const upper = pack.uppercase || (theme.name === 'neon-hud' && pack.name !== 'editorial');
  const k = fps / 30;
  let wi = 0;   // running word index across lines (for the stagger)
  const word = (w: string, key: number) => {
    const i = wi++;
    let style: React.CSSProperties = {display: 'inline-block'};
    if (el.enter === 'none') {
      // `enter: none` = a hard cut on the spoken word: fully visible on its frame (word sync), no pack entrance
    } else if (pack.title === 'slam-stagger') {
      // the first word is on screen from its own frame (a title must read the frame after its word is said)
      const r = ramp(frame, el.inF + i * 3 * k, 5 * k), from = i === 0 ? 1.06 : 1.1;
      style = {...style, opacity: frame >= el.inF + i * 3 * k ? 1 : 0, transform: `scale(${from - (from - 1) * r})`};
    } else if (pack.title === 'slide-blur') {
      // readable within 4 frames of its word (opacity), the slide/blur settle over 8
      const s0 = el.inF + i * 2 * k, o = frame >= s0 ? 0.6 + 0.4 * ramp(frame, s0, 4 * k) : 0, r = ramp(frame, s0, 8 * k);
      style = {...style, opacity: o, transform: `translateY(${30 * unit * (1 - r)}px)`, filter: `blur(${6 * unit * (1 - r)}px)`};
    } else if (pack.title === 'fade-track') {
      const o = frame >= el.inF ? 0.6 + 0.4 * ramp(frame, el.inF, 4 * k) : 0, r = ramp(frame, el.inF, 12 * k);
      style = {...style, opacity: o, letterSpacing: `${0.03 - 0.05 * r}em`};
    } else {
      const r = ramp(frame, el.inF, 4 * k);
      style = {...style, transform: `scale(${1.09 - 0.09 * r})`};
    }
    return <span key={key} style={style}>{w}</span>;
  };
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center',
      justifyContent: 'center', textAlign: 'center'}}>
      {lines.map((l, i) => {
        const size = Math.min(maxSize, box.w * 0.96 / (Math.max(1, l.length) * pack.charW));
        const highlight = i === lines.length - 1 && (lines.length > 1 || el.state === 'problem' || el.state === 'solution');
        return (
          <div key={i} style={{fontFamily: stack(theme, 'display'), fontWeight: theme.displayWeight,
            fontSize: size, lineHeight: 1, letterSpacing: '-0.035em', color: highlight ? col : theme.fg,
            textTransform: upper ? 'uppercase' : 'none', textShadow: highlight ? `0 0 ${36 * unit}px ${col}44` : 'none',
            fontStyle: pack.name === 'editorial' ? 'italic' : 'normal', whiteSpace: 'nowrap'}}>
            {l.split(/\s+/).flatMap((w, j) => (j ? [' ', word(w, j)] : [word(w, j)]))}
          </div>
        );
      })}
      {sub && <div style={{marginTop: Math.min(32 * unit, box.h * 0.045), fontFamily: stack(theme, 'body'),
        fontSize: Math.min(52 * unit, box.h * 0.12, box.w / (sub.length * 0.61)), fontWeight: pack.bodyWeight,
        lineHeight: 1.15, color: theme.fg, opacity: 0.86}}>{sub}</div>}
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
