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
  if (scene.heroUntil && frame < scene.heroUntil) {
    const words = scene.title.trim().split(/\s+/);
    const widthPx = safe.w * width;
    const heightPx = (safe.h - 0.15) * height;
    const longest = Math.max(...words.map(w => w.length), 1);
    const size = Math.min(0.24 * u, widthPx / (longest * theme.pack.charW),
      Math.sqrt(widthPx * heightPx / Math.max(1, scene.title.length)));
    return (
      <div style={{position: 'absolute', top: (safe.y + 0.045) * height, height: heightPx,
        left: safe.x * width, width: widthPx, display: 'flex', alignItems: 'center', justifyContent: 'center',
        opacity: 0.75 + t * 0.25, transform: 'scale(' + (0.94 + t * 0.06) + ')'}}>
        <div style={{fontFamily: stack(theme, 'display'), fontWeight: theme.displayWeight, fontSize: size,
          lineHeight: 1.05, textAlign: 'center', textWrap: 'balance', color: theme.fg, letterSpacing: '-0.04em'}}>
          {words.slice(0, -1).join(' ')}{' '}
          <span style={{color: stateColor(theme, scene.state)}}>{words[words.length - 1]}</span>
        </div>
      </div>
    );
  }
  const parts = scene.title.trim().split(/\s+/);
  const focus = parts.pop();
  const size = Math.min(u * 0.092, safe.w * width / (scene.title.length * theme.pack.charW));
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
