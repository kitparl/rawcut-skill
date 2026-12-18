import React from 'react';
import type {ElementComponent} from '../../components/contract';
import {stack, glow} from '../../themes';
import {ramp} from '../../timing';

/** Hook: terms slam in one by one on their spoken word; a shared prefix glows in the accent colour.
 *  props.terms [{prefix, rest, t}] (t in seconds), props.similar_t: all three pulse together ("similar lagte"). */
const TermStack: ElementComponent = ({props, theme, box, frame, fps, unit}) => {
  const terms = (props.terms as {prefix: string; rest: string; t: number}[]) ?? [];
  const F = (t: unknown) => Math.round(Number(t ?? 0) * fps);
  const simF = F(props.similar_t ?? 1e9);
  const pulse = frame >= simF ? Math.max(0, 1 - (frame - simF) / (fps * 0.6)) : 0;
  const rowH = box.h / terms.length;
  const longest = Math.max(...terms.map((t) => (t.prefix + t.rest).length));
  const size = Math.min(rowH * 0.62, (box.w / longest) * 1.62);
  return (
    <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
      {terms.map((t, i) => {
        const a = ramp(frame, F(t.t), 7);
        return (
          <div key={i} style={{height: rowH, display: 'flex', alignItems: 'center', justifyContent: 'center',
            opacity: a, transform: `scale(${1.25 - 0.25 * a + pulse * 0.04})`, whiteSpace: 'nowrap',
            fontFamily: stack(theme, 'display'), fontWeight: 800, fontSize: size, letterSpacing: -size * 0.02,
            textTransform: 'uppercase', lineHeight: 1}}>
            <span style={{color: theme.accent, textShadow: glow(theme, theme.accent, 16 + pulse * 20)}}>{t.prefix}</span>
            <span style={{color: theme.fg}}>{t.rest}</span>
          </div>
        );
      })}
      <div style={{height: 0, width: 0, fontSize: unit}} />
    </div>
  );
};

export default TermStack;
