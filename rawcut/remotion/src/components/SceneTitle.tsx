import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {Box, Scene} from '../types';
import {ramp} from '../timing';
import {glow, stack, stateColor, type Theme} from '../themes';

const LABEL: Record<string, string> = {problem: 'PROBLEM', solution: 'SOLUTION', neutral: ''};

/** Short scene title under the series header; re-enters at every scene start. */
export const SceneTitle: React.FC<{theme: Theme; safe: Box; scene?: Scene}> = ({theme, safe, scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  if (!scene || !scene.title) return null;
  const t = ramp(frame, scene.from, Math.round(fps / 3));
  const col = stateColor(theme, scene.state);
  const label = LABEL[scene.state];
  return (
    <div style={{position: 'absolute', left: safe.x * width, width: safe.w * width, top: (safe.y + 0.042) * height,
      textAlign: 'center', opacity: t, transform: `translateY(${(1 - t) * width * 0.02}px)`}}>
      {label && theme.name === 'neon-hud' ? (
        <div style={{display: 'inline-flex', alignItems: 'center', gap: width * 0.01, padding: `${width * 0.004}px ${width * 0.014}px`,
          border: `1.5px solid ${col}88`, borderRadius: 999, color: col, fontFamily: stack(theme, 'mono'),
          fontSize: width * 0.019, letterSpacing: width * 0.003, marginBottom: width * 0.012, boxShadow: glow(theme, `${col}66`, 10)}}>
          <span style={{width: width * 0.009, height: width * 0.009, borderRadius: 99, backgroundColor: col}} />
          {label}
        </div>
      ) : null}
      <div style={{color: theme.fg, fontFamily: stack(theme, 'display'), fontWeight: theme.name === 'mono-dot' ? 500 : 600,
        fontSize: width * (theme.name === 'mono-dot' ? 0.040 : 0.044), letterSpacing: -width * 0.0004, lineHeight: 1.15}}>
        {scene.title}
      </div>
    </div>
  );
};
