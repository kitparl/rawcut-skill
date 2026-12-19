import {contrastInk} from '../themes';
import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {Mono, Panel, stagger} from './ui';

type Field = {label: string; value?: string; secret?: boolean};

/** Login / signup form mock. Values type in field by field; secrets render as dots. */
export const Form: ElementComponent = ({props, theme, el, frame, unit}) => {
  const fields = (props.fields as Field[]) ?? [];
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center'}}>
      <Panel theme={theme} unit={unit} style={{width: '100%', padding: 34 * unit}}>
        {props.title ? <div style={{fontFamily: stack(theme, 'display'), fontWeight: 700, fontSize: 40 * unit, color: theme.fg}}>
          {String(props.title)}</div> : null}
        {props.subtitle ? <Mono theme={theme} size={22 * unit} style={{display: 'block', marginTop: 6 * unit}}>{String(props.subtitle)}</Mono> : null}
        {fields.map((f, i) => {
          const t = stagger(frame, el.inF + 6, i, 10, 10);
          const v = f.secret ? '•'.repeat(Math.max(6, (f.value ?? '').length)) : (f.value ?? '');
          const shown = v.slice(0, Math.round(v.length * t));
          return (
            <div key={i} style={{marginTop: 26 * unit}}>
              <Mono theme={theme} size={20 * unit} style={{textTransform: 'uppercase'}}>{f.label}</Mono>
              <div style={{marginTop: 8 * unit, padding: `${16 * unit}px ${20 * unit}px`, borderRadius: 12 * unit,
                border: `${1.6 * unit}px solid ${t > 0 && t < 1 ? theme.accent : theme.panelBorder}`,
                backgroundColor: theme.name === 'neon-hud' ? 'rgba(0,0,0,0.3)' : '#111113', fontFamily: stack(theme, 'mono'),
                fontSize: 30 * unit, color: theme.fg, minHeight: 36 * unit}}>{shown || ' '}</div>
            </div>
          );
        })}
        {props.button ? (
          <div style={{marginTop: 32 * unit, padding: `${18 * unit}px 0`, borderRadius: 14 * unit, textAlign: 'center',
            backgroundColor: theme.accent, color: contrastInk(theme.accent), fontFamily: stack(theme, 'body'),
            fontWeight: 700, fontSize: 30 * unit}}>{String(props.button)}</div>
        ) : null}
      </Panel>
    </div>
  );
};
