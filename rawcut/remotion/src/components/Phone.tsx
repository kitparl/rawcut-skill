import React from 'react';
import type {ElementComponent} from './contract';
import {Nested} from './Nested';
import {Mono} from './ui';

/** Phone outline (dot-matrix body on mono-dot, neon edge on neon-hud) with an optional nested screen. */
export const Phone: ElementComponent = (ctx) => {
  const {props, theme, box, unit} = ctx;
  const h = box.h * (props.caption ? 0.9 : 1);
  const w = Math.min(box.w * 0.62, h * 0.5);
  const r = w * 0.16;
  const screen = props.screen as {type: string; props?: Record<string, unknown>} | undefined;
  const pad = w * 0.06;
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
      <div style={{width: w, height: h, borderRadius: r, position: 'relative',
        border: `${3 * unit}px solid ${theme.name === 'neon-hud' ? `${theme.accent}AA` : `${theme.fg}CC`}`,
        boxShadow: theme.glow > 0 ? `0 0 ${30 * unit}px ${theme.accent}33` : 'none',
        backgroundColor: theme.name === 'mono-dot' ? '#050505' : theme.panel,
        backgroundImage: theme.name === 'mono-dot' && !screen ? `radial-gradient(${theme.fg}55 ${1.4 * unit}px, transparent ${1.7 * unit}px)` : 'none',
        backgroundSize: `${10 * unit}px ${10 * unit}px`}}>
        <div style={{position: 'absolute', top: pad * 0.7, left: '50%', width: w * 0.28, height: w * 0.06,
          transform: 'translateX(-50%)', borderRadius: 99, backgroundColor: theme.name === 'mono-dot' ? '#000' : '#020805',
          border: `${1.5 * unit}px solid ${theme.panelBorder}`}} />
        {screen ? (
          <div style={{position: 'absolute', left: pad, top: pad * 2.2, width: w - 2 * pad, height: h - pad * 3.2}}>
            <Nested ctx={ctx} child={screen} w={w - 2 * pad} h={h - pad * 3.2} />
          </div>
        ) : null}
      </div>
      {props.caption ? <Mono theme={theme} size={24 * unit} style={{marginTop: 14 * unit}}>{String(props.caption)}</Mono> : null}
    </div>
  );
};
