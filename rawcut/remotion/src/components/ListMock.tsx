import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {Mono, Panel, stagger} from './ui';

type Item = {text: string; sub?: string; icon?: string; active?: boolean; inF?: number};

/** Settings-style list (Wi-Fi networks, inbox, menu). Rows stagger in, or appear at their anchors. */
export const ListMock: ElementComponent = ({props, theme, el, frame, unit}) => {
  const items = (props.items as Item[]) ?? [];
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center'}}>
      <Panel theme={theme} unit={unit} style={{width: '100%', padding: `${20 * unit}px 0`}}>
        {props.title ? (
          <div style={{padding: `${6 * unit}px ${30 * unit}px ${18 * unit}px`, display: 'flex', justifyContent: 'space-between',
            alignItems: 'center', borderBottom: `${1.4 * unit}px solid ${theme.panelBorder}`}}>
            <span style={{fontFamily: stack(theme, 'body'), fontWeight: 700, fontSize: 34 * unit, color: theme.fg}}>{String(props.title)}</span>
            <div style={{width: 60 * unit, height: 34 * unit, borderRadius: 99, backgroundColor: theme.accent, position: 'relative'}}>
              <div style={{position: 'absolute', right: 4 * unit, top: 4 * unit, width: 26 * unit, height: 26 * unit, borderRadius: 99, backgroundColor: '#FFF'}} />
            </div>
          </div>
        ) : null}
        {items.map((it, i) => {
          const start = it.inF ?? el.inF + 6 + i * 6;
          if (frame < start) return null;
          const t = stagger(frame, start, 0, 0, 8);
          return (
            <div key={i} style={{display: 'flex', alignItems: 'center', gap: 22 * unit, padding: `${18 * unit}px ${30 * unit}px`,
              opacity: t, transform: `translateX(${(1 - t) * 20 * unit}px)`,
              backgroundColor: it.active ? `${theme.accent}18` : 'transparent'}}>
              <div style={{width: 18 * unit, height: 18 * unit, borderRadius: 99, flexShrink: 0,
                backgroundColor: it.active ? theme.accent : 'transparent', border: `${2 * unit}px solid ${it.active ? theme.accent : theme.muted}`}} />
              <div style={{flex: 1}}>
                <div style={{fontFamily: stack(theme, 'body'), fontWeight: 600, fontSize: 32 * unit, color: theme.fg}}>{it.text}</div>
                {it.sub ? <Mono theme={theme} size={20 * unit}>{it.sub}</Mono> : null}
              </div>
              {it.icon ? <Mono theme={theme} size={22 * unit} color={theme.fg}>{it.icon}</Mono> : null}
            </div>
          );
        })}
      </Panel>
    </div>
  );
};
