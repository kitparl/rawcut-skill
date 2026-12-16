import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {Mono, Panel} from './ui';

/** Generic post / news card. Initials avatar only (no real profile photos or platform logos). */
export const SocialCard: ElementComponent = ({props, theme, unit}) => {
  const name = String(props.name ?? '');
  const initials = name.split(/\s+/).map((p) => p.charAt(0)).join('').slice(0, 2).toUpperCase();
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center'}}>
      <Panel theme={theme} unit={unit} style={{width: '100%', padding: 32 * unit}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 18 * unit}}>
          <div style={{width: 72 * unit, height: 72 * unit, borderRadius: 99, backgroundColor: `${theme.accent}33`,
            border: `${2 * unit}px solid ${theme.accent}`, display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontFamily: stack(theme, 'display'), fontWeight: 700, fontSize: 28 * unit, color: theme.fg}}>{initials}</div>
          <div style={{flex: 1}}>
            <div style={{fontFamily: stack(theme, 'body'), fontWeight: 700, fontSize: 32 * unit, color: theme.fg}}>{name}</div>
            <Mono theme={theme} size={20 * unit}>{[props.handle, props.outlet].filter(Boolean).map(String).join('  ·  ')}</Mono>
          </div>
          {props.date ? <Mono theme={theme} size={20 * unit}>{String(props.date)}</Mono> : null}
        </div>
        <div style={{marginTop: 22 * unit, fontFamily: stack(theme, 'body'), fontWeight: 500, fontSize: 36 * unit, lineHeight: 1.32,
          color: theme.fg}}>{String(props.text ?? '')}</div>
      </Panel>
    </div>
  );
};
