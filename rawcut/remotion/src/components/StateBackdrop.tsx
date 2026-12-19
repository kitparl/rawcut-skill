import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../types';
import {stateColor, type Theme} from '../themes';
import {ramp} from '../timing';

/** Flowing contours on hero cards, drafting dots for technical scenes, soft light elsewhere. */
const Atmosphere: React.FC<{theme: Theme; scene?: Scene}> = ({theme, scene}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const drift = Math.sin(frame / fps * 0.48);
  const col = stateColor(theme, scene?.state ?? 'neutral');
  const hero = frame < (scene?.heroUntil ?? 0) || scene?.elements.some(e => e.type === 'title_card' && e.box.h > 0.2);
  const technical = scene?.elements.some(e => ['diagram', 'terminal', 'code_card', 'line_chart', 'bar_chart'].includes(e.type));
  const pitch = Math.min(width, height) / 26;
  const side = scene?.state === 'problem' ? 94 : 6;
  return (
    <AbsoluteFill style={{backgroundColor: theme.bg,
      backgroundImage: `radial-gradient(ellipse 85% 60% at ${side + drift * 6}% 18%, ${col}${hero ? '3a' : '20'}, transparent),
        radial-gradient(ellipse 80% 55% at ${100 - side}% 84%, ${col}18, transparent)`}}>
      {hero ? (
        <svg viewBox="0 0 1000 1600" preserveAspectRatio="none" width="100%" height="100%" fill="none" stroke={col}>
          {[0, 1].map(i => (
            <g key={i} transform={i ? 'rotate(180 500 800)' : undefined} opacity={i ? 0.46 : 0.8}>
              {Array.from({length: 24}, (_, j) =>
                <path key={j} opacity={0.32 - j * 0.012} strokeWidth={1.4}
                  d={`M -30 ${-120 + j * 16} C 440 ${380 + drift * 52 + j * 9} 680 ${-130 + j * 4} 1040 ${270 + j * 12}`} />)}
            </g>
          ))}
        </svg>
      ) : technical ? (
        <AbsoluteFill style={{backgroundImage: `radial-gradient(${col}33 1.3px, transparent 1.6px)`,
          backgroundSize: `${pitch}px ${pitch}px`, maskImage: 'radial-gradient(ellipse, black, transparent 80%)'}} />
      ) : null}
    </AbsoluteFill>
  );
};

export const StateBackdrop: React.FC<{theme: Theme; scenes: Scene[]}> = ({theme, scenes}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const i = scenes.findIndex(s => frame >= s.from && frame < s.to);
  const scene = scenes[i];
  const mix = i > 0 && scene.transition !== 'cut' ? ramp(frame, scene.from, fps * 0.35) : 1;
  return (
    <AbsoluteFill>
      {mix < 1 && <Atmosphere theme={theme} scene={scenes[i - 1]} />}
      <AbsoluteFill style={{opacity: mix}}><Atmosphere theme={theme} scene={scene} /></AbsoluteFill>
    </AbsoluteFill>
  );
};
