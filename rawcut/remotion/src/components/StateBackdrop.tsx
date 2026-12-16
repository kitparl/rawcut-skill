import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../types';
import type {Theme} from '../themes';

const TINT: Record<string, Record<string, string>> = {
  'neon-hud': {neutral: 'rgba(57,255,136,0.10)', problem: 'rgba(255,59,78,0.20)', solution: 'rgba(57,255,136,0.16)'},
  'mono-dot': {neutral: 'rgba(59,130,246,0.00)', problem: 'rgba(255,77,94,0.12)', solution: 'rgba(52,211,153,0.08)'},
};

/** Background + state tint (problem red / solution green) cross-fading at scene boundaries. */
export const StateBackdrop: React.FC<{theme: Theme; scenes: Scene[]}> = ({theme, scenes}) => {
  const frame = useCurrentFrame();
  const {fps, width} = useVideoConfig();
  const k = Math.max(0, scenes.findIndex((s) => frame >= s.from && frame < s.to));
  const cur = scenes[k]?.state ?? 'neutral';
  const prev = k > 0 ? scenes[k - 1].state : cur;
  const mix = scenes[k] ? interpolate(frame, [scenes[k].from, scenes[k].from + Math.round(fps * 0.4)], [0, 1],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 1;
  const tint = TINT[theme.name];
  const grid = Math.round(width / 20);
  return (
    <AbsoluteFill style={{backgroundColor: theme.bg}}>
      {[[prev, 1 - mix], [cur, mix]].map(([s, o], i) => (
        <AbsoluteFill key={i} style={{opacity: o as number,
          background: `radial-gradient(120% 70% at 50% 42%, ${tint[s as string]} 0%, rgba(0,0,0,0) 70%)`}} />
      ))}
      {theme.name === 'neon-hud' ? (
        <AbsoluteFill style={{opacity: 0.05,
          backgroundImage: `linear-gradient(${theme.accent} 1px, transparent 1px), linear-gradient(90deg, ${theme.accent} 1px, transparent 1px)`,
          backgroundSize: `${grid}px ${grid}px`}} />
      ) : (
        <AbsoluteFill style={{opacity: 0.08,
          backgroundImage: `radial-gradient(${theme.fg} 1.2px, transparent 1.4px)`, backgroundSize: `${grid}px ${grid}px`}} />
      )}
      <AbsoluteFill style={{background: 'radial-gradient(130% 90% at 50% 45%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.65) 100%)'}} />
    </AbsoluteFill>
  );
};
