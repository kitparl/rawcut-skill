import {contrastInk} from '../themes';
import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {Mono, Panel} from './ui';

/** Lock-screen style notification banner (generic app glyph, no third-party logos). */
export const Notification: ElementComponent = ({props, theme, unit, tIn}) => (
  <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center',
    transform: `translateY(${(1 - tIn) * -30 * unit}px)`}}>
    <Panel theme={theme} unit={unit} style={{width: '100%', padding: 26 * unit, display: 'flex', gap: 22 * unit, alignItems: 'center',
      borderRadius: 34 * unit, backgroundColor: theme.name === 'neon-hud' ? 'rgba(14,40,26,0.92)' : 'rgba(28,28,30,0.96)'}}>
      <div style={{width: 74 * unit, height: 74 * unit, borderRadius: 18 * unit, flexShrink: 0, backgroundColor: theme.accent,
        display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: stack(theme, 'display'), fontWeight: 700,
        fontSize: 36 * unit, color: contrastInk(theme.accent)}}>
        {String(props.app ?? props.title ?? '?').trim().charAt(0).toUpperCase()}
      </div>
      <div style={{flex: 1, minWidth: 0}}>
        <div style={{display: 'flex', justifyContent: 'space-between'}}>
          <Mono theme={theme} size={20 * unit} style={{textTransform: 'uppercase'}}>{String(props.app ?? '')}</Mono>
          <Mono theme={theme} size={20 * unit}>{String(props.time ?? 'now')}</Mono>
        </div>
        <div style={{fontFamily: stack(theme, 'body'), fontWeight: 700, fontSize: 32 * unit, color: theme.fg, marginTop: 6 * unit}}>
          {String(props.title ?? '')}
        </div>
        {props.body ? <div style={{fontFamily: stack(theme, 'body'), fontSize: 28 * unit, color: theme.fg, opacity: 0.75,
          marginTop: 4 * unit, lineHeight: 1.3}}>{String(props.body)}</div> : null}
      </div>
    </Panel>
  </div>
);
