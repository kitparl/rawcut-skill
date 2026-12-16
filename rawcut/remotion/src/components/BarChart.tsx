import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {stagger} from './ui';

type Bar = {label: string; value: number; highlight?: boolean};

/** Horizontal bars growing one after another; highlighted bar in accent. */
export const BarChart: ElementComponent = ({props, theme, el, frame, unit}) => {
  const items = (props.items as Bar[]) ?? [];
  const max = Math.max(...items.map((i) => i.value), 1);
  const unitTxt = props.unit ? ` ${String(props.unit).toUpperCase()}` : '';
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 26 * unit}}>
      {props.title ? <div style={{fontFamily: stack(theme, 'display'), fontWeight: 600, fontSize: 38 * unit, color: theme.fg}}>{String(props.title)}</div> : null}
      {items.map((it, i) => {
        const t = stagger(frame, el.inF + 6, i, 7, 14);
        const col = it.highlight ? theme.accent : `${theme.accent}88`;
        return (
          <div key={i}>
            <div style={{display: 'flex', justifyContent: 'space-between', fontFamily: stack(theme, 'body'), fontSize: 26 * unit,
              color: theme.fg, marginBottom: 8 * unit}}>
              <span>{it.label}</span>
              <span style={{fontFamily: stack(theme, 'mono'), color: theme.muted, fontSize: 22 * unit}}>
                {Math.round(it.value * t).toLocaleString('en-IN')}{unitTxt}</span>
            </div>
            <div style={{height: 16 * unit, borderRadius: 99, backgroundColor: `${theme.muted}33`, overflow: 'hidden'}}>
              <div style={{width: `${(it.value / max) * 100 * t}%`, height: '100%', borderRadius: 99, backgroundColor: col,
                boxShadow: theme.glow > 0 && it.highlight ? `0 0 ${14 * unit}px ${theme.accent}` : 'none'}} />
            </div>
          </div>
        );
      })}
    </div>
  );
};
