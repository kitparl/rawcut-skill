import {contrastInk} from '../themes';
import React from 'react';
import type {ElementComponent} from './contract';
import {glow, stack} from '../themes';
import {ramp} from '../timing';

/** Closing card: one line, a CTA pill, the brand handle. */
export const EndCard: ElementComponent = ({props, theme, el, frame, unit}) => {
  const b = ramp(frame, el.inF + 8, 10), h = ramp(frame, el.inF + 14, 10);
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
      textAlign: 'center'}}>
      <div style={{fontFamily: stack(theme, 'display'), fontWeight: theme.displayWeight, fontSize: 60 * unit, color: theme.fg,
        lineHeight: 1.12, letterSpacing: -0.6 * unit}}>{String(props.line ?? '')}</div>
      <div style={{marginTop: 36 * unit, opacity: b, transform: `scale(${0.9 + 0.1 * b})`, padding: `${16 * unit}px ${46 * unit}px`,
        borderRadius: 99, backgroundColor: theme.accent, color: contrastInk(theme.accent),
        fontFamily: stack(theme, 'mono'), fontWeight: 700, fontSize: 26 * unit, letterSpacing: 4 * unit, textTransform: 'uppercase',
        boxShadow: glow(theme, theme.accent, 16)}}>{String(props.cta ?? 'Follow')}</div>
      {Boolean(props.handle) && <div style={{marginTop: 20 * unit, opacity: h, fontFamily: stack(theme, 'mono'), fontSize: 26 * unit, color: theme.muted}}>
        {String(props.handle)}</div>}
    </div>
  );
};
