import {contrastInk} from '../themes';
import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {Mono, Panel, stagger} from './ui';

type Msg = {from: 'me' | 'them'; text: string; name?: string; inF?: number};

/** Chat thread; messages appear at their anchors (inF), else spread over the first 70% of the visible span. */
export const Chat: ElementComponent = ({props, theme, el, frame, unit}) => {
  const msgs = (props.messages as Msg[]) ?? [];
  const span = Math.max(1, (el.outF - el.inF) * 0.7);
  const at = (m: Msg, k: number) => m.inF ?? Math.round(el.inF + 4 + (k * span) / Math.max(1, msgs.length));
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center'}}>
    <Panel theme={theme} unit={unit} style={{width: '100%', maxHeight: '100%', display: 'flex', flexDirection: 'column'}}>
      {props.title ? (
        <div style={{padding: `${18 * unit}px ${26 * unit}px`, borderBottom: `${1.4 * unit}px solid ${theme.panelBorder}`}}>
          <Mono theme={theme} size={22 * unit} color={theme.fg}>{String(props.title)}</Mono>
        </div>
      ) : null}
      <div style={{display: 'flex', flexDirection: 'column', justifyContent: 'flex-end', gap: 16 * unit, padding: 26 * unit,
        minHeight: msgs.length * 92 * unit}}>
        {msgs.map((m, k) => {
          const t = stagger(frame, at(m, k), 0, 0, 7);
          if (frame < at(m, k)) return null;
          const me = m.from === 'me';
          return (
            <div key={k} style={{alignSelf: me ? 'flex-end' : 'flex-start', maxWidth: '78%', opacity: t,
              transform: `translateY(${(1 - t) * 18 * unit}px) scale(${0.96 + 0.04 * t})`, transformOrigin: me ? 'right bottom' : 'left bottom'}}>
              {m.name ? <Mono theme={theme} size={18 * unit} style={{display: 'block', marginBottom: 6 * unit}}>{m.name}</Mono> : null}
              <div style={{padding: `${16 * unit}px ${22 * unit}px`, borderRadius: 26 * unit,
                borderBottomRightRadius: me ? 8 * unit : 26 * unit, borderBottomLeftRadius: me ? 26 * unit : 8 * unit,
                backgroundColor: me ? theme.accent : (theme.name === 'neon-hud' ? 'rgba(232,255,241,0.08)' : '#1C1C1F'),
                color: me ? (contrastInk(theme.accent)) : theme.fg,
                fontFamily: stack(theme, 'body'), fontWeight: 500, fontSize: 32 * unit, lineHeight: 1.3}}>{m.text}</div>
            </div>
          );
        })}
      </div>
    </Panel>
    </div>
  );
};
