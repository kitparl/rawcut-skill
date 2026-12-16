import React from 'react';
import type {ElementComponent} from './contract';
import {stack, stateColor} from '../themes';
import {ramp} from '../timing';
import {textGlow} from './ui';

/** Big number counting up (Indian digit grouping), with a mono label. */
export const Counter: ElementComponent = ({props, theme, box, el, frame, fps, unit}) => {
  const from = Number(props.from ?? 0), to = Number(props.to ?? 0);
  const dec = Number(props.decimals ?? 0);
  const t = ramp(frame, el.inF, Math.round(fps * 1.2));
  const v = from + (to - from) * t;
  const txt = `${props.prefix ?? ''}${v.toLocaleString('en-IN', {minimumFractionDigits: dec, maximumFractionDigits: dec})}${t >= 1 ? props.suffix ?? '' : ''}`;
  const full = `${props.prefix ?? ''}${to.toLocaleString('en-IN', {maximumFractionDigits: dec})}${props.suffix ?? ''}`;
  const size = Math.min(box.h * 0.5, box.w / (full.length * 0.62));
  const st = el.state ?? 'neutral';
  const col = st === 'neutral' ? theme.accent : stateColor(theme, st);
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
      <div style={{fontFamily: stack(theme, 'display'), fontWeight: 700, fontSize: size, color: col, lineHeight: 1,
        letterSpacing: -size * 0.02, fontVariantNumeric: 'tabular-nums', textShadow: textGlow(theme, col, 20)}}>{txt}</div>
      {props.label ? <div style={{marginTop: 18 * unit, fontFamily: stack(theme, 'mono'), fontSize: 24 * unit, color: theme.muted,
        letterSpacing: 4 * unit, textTransform: 'uppercase'}}>{String(props.label)}</div> : null}
    </div>
  );
};
