import React from 'react';
import type {ElementComponent} from './contract';
import {Nested} from './Nested';
import {Dots, Mono, Panel} from './ui';

/** Browser window: tab, URL bar, then nested children stacked in the page area. */
export const Browser: ElementComponent = (ctx) => {
  const {props, theme, box, unit} = ctx;
  const kids = (props.children as {type: string; props?: Record<string, unknown>}[] | undefined) ?? [];
  const chrome = 112 * unit;
  const pageH = box.h - chrome;
  return (
    <Panel theme={theme} unit={unit} style={{width: '100%', height: '100%'}}>
      <div style={{display: 'flex', alignItems: 'center', gap: 18 * unit, padding: `${16 * unit}px ${22 * unit}px 0`}}>
        <Dots unit={unit} />
        <div style={{padding: `${8 * unit}px ${18 * unit}px`, borderRadius: `${10 * unit}px ${10 * unit}px 0 0`,
          backgroundColor: theme.name === 'neon-hud' ? `${theme.accent}14` : '#1A1A1D', maxWidth: box.w * 0.55, overflow: 'hidden', whiteSpace: 'nowrap'}}>
          <Mono theme={theme} size={20 * unit} color={theme.fg}>{String(props.title ?? props.url ?? '')}</Mono>
        </div>
      </div>
      <div style={{margin: `${10 * unit}px ${22 * unit}px`, padding: `${10 * unit}px ${18 * unit}px`, borderRadius: 99,
        backgroundColor: theme.name === 'neon-hud' ? 'rgba(0,0,0,0.35)' : '#141416', border: `${1.2 * unit}px solid ${theme.panelBorder}`}}>
        <Mono theme={theme} size={22 * unit}>{String(props.url ?? '')}</Mono>
      </div>
      <div style={{display: 'flex', flexDirection: 'column', gap: 18 * unit, padding: 22 * unit, height: pageH - 44 * unit}}>
        {kids.map((k, i) => (
          <Nested key={i} ctx={ctx} child={k} w={box.w - 44 * unit} h={(pageH - 44 * unit - 18 * unit * (kids.length - 1)) / Math.max(1, kids.length)} />
        ))}
      </div>
    </Panel>
  );
};
