import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {Box} from '../types';
import {glow, stack, type Theme} from '../themes';

/** Persistent series header: series name, handle + episode, and a segmented progress rail. */
export const SeriesFrame: React.FC<{theme: Theme; safe: Box; series?: {name: string; handle: string; episode?: number | null};
  sceneStarts: number[]}> = ({theme, safe, series, sceneStarts}) => {
  const frame = useCurrentFrame();
  const {width, height, durationInFrames} = useVideoConfig();
  if (!series) return null;
  const left = safe.x * width, w = safe.w * width, top = safe.y * height;
  const ep = series.episode != null ? `EP ${String(series.episode).padStart(2, '0')}` : '';
  const font = stack(theme, 'mono');
  const bounds = [...sceneStarts, durationInFrames];
  return (
    <div style={{position: 'absolute', left, top, width: w}}>
      <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', fontFamily: font,
        fontSize: width * 0.024, letterSpacing: width * 0.0035, textTransform: 'uppercase'}}>
        <span style={{color: theme.fg, fontWeight: 700}}>{series.name}</span>
        <span style={{color: theme.muted}}>{[series.handle, ep].filter(Boolean).join('  ·  ')}</span>
      </div>
      <div style={{display: 'flex', gap: width * 0.008, marginTop: width * 0.014}}>
        {bounds.slice(0, -1).map((a, i) => {
          const b = bounds[i + 1];
          const fill = Math.min(1, Math.max(0, (frame - a) / Math.max(1, b - a)));
          return (
            <div key={i} style={{flex: b - a, height: Math.max(2, width * 0.0035), backgroundColor: `${theme.muted}55`,
              borderRadius: 4, overflow: 'hidden'}}>
              <div style={{width: `${fill * 100}%`, height: '100%', backgroundColor: theme.accent,
                boxShadow: glow(theme, theme.accent, 8)}} />
            </div>
          );
        })}
      </div>
    </div>
  );
};
