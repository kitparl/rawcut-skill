import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {Box, Scene} from '../types';
import {ramp} from '../timing';
import {stack, stateColor, type Theme} from '../themes';

export const SceneTitle: React.FC<{theme: Theme; safe: Box; scene?: Scene}> = ({theme, safe, scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  if (!scene?.title) return null;
  const t = ramp(frame, scene.from, fps * 0.28);
  const u = Math.min(width, height);
  const parts = scene.title.trim().split(/\s+/);
  const focus = parts.pop();
  const size = Math.min(u * 0.076, safe.w * width / (scene.title.length * theme.pack.charW));
  return (
    <div style={{position: 'absolute', left: safe.x * width, width: safe.w * width,
      top: (scene.headingY ?? safe.y + 0.042) * height, color: theme.fg, opacity: t,
      transform: `translateY(${(1 - t) * u * 0.025}px)`, fontFamily: stack(theme, 'display'),
      fontWeight: theme.displayWeight, fontSize: size, lineHeight: 1.15, letterSpacing: '-0.025em',
      textShadow: `0 2px 10px ${theme.bg}99`}}>
      {parts.length > 0 && parts.join(' ') + ' '}
      <span style={{color: stateColor(theme, scene.state)}}>{focus}</span>
    </div>
  );
};
