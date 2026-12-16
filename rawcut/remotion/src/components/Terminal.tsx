import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {Dots, Mono, Panel} from './ui';

/** Terminal that types its lines across the first 70% of the visible span (enter: type). */
export const Terminal: ElementComponent = ({props, theme, el, frame, unit}) => {
  const lines = (props.lines as string[]) ?? [];
  const total = lines.reduce((a, l) => a + l.length, 0) || 1;
  const span = Math.max(1, (el.outF - el.inF) * 0.7);
  let budget = Math.floor(((frame - el.inF) / span) * total);
  if (el.enter !== 'type') budget = total;
  const cursorOn = Math.floor(frame / 15) % 2 === 0;
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center'}}>
    <Panel theme={theme} unit={unit} style={{width: '100%', maxHeight: '100%', backgroundColor: theme.name === 'neon-hud' ? 'rgba(2,10,6,0.92)' : '#060607'}}>
      <div style={{display: 'flex', alignItems: 'center', gap: 18 * unit, padding: `${16 * unit}px ${22 * unit}px`,
        borderBottom: `${1.4 * unit}px solid ${theme.panelBorder}`}}>
        <Dots unit={unit} />
        <Mono theme={theme} size={20 * unit}>{String(props.title ?? 'terminal')}</Mono>
      </div>
      <div style={{padding: 26 * unit, fontFamily: stack(theme, 'mono'), fontSize: 30 * unit, lineHeight: 1.55, color: theme.fg,
        minHeight: lines.length * 30 * unit * 1.55}}>
        {lines.map((l, i) => {
          if (budget <= 0) return null;
          const shown = l.slice(0, Math.max(0, budget));
          budget -= l.length;
          const isCmd = l.startsWith('$');
          return (
            <div key={i} style={{whiteSpace: 'pre-wrap', color: isCmd ? theme.accent : theme.fg}}>
              {shown}{budget <= 0 && cursorOn ? <span style={{backgroundColor: theme.fg}}>{' '}</span> : null}
            </div>
          );
        })}
      </div>
    </Panel>
    </div>
  );
};
