import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {Box, ExplainerProps} from '../types';
import {stack, type Theme} from '../themes';

/** Each item is opt-in. A series can still set fonts and colors without displaying any header. */
export const SeriesFrame: React.FC<{theme: Theme; safe: Box; series: ExplainerProps['series'];
  sceneStarts: number[]}> = ({theme, safe, series, sceneStarts}) => {
  const frame = useCurrentFrame();
  const {width, height, durationInFrames} = useVideoConfig();
  if (!series) return null;
  const u = Math.min(width, height);
  const ep = series.episode != null ? `EP ${String(series.episode).padStart(2, '0')}` : '';
  const right = [series.handle, ep].filter(Boolean).join('  ·  ');
  const showText = Boolean(series.name || right);
  const bounds = [...sceneStarts, durationInFrames];
  const truncate = {whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'} as const;
  return (
    <div style={{position: 'absolute', left: safe.x * width, top: safe.y * height, width: safe.w * width}}>
      {showText && <div style={{display: 'flex', justifyContent: 'space-between', gap: u * 0.02,
        color: theme.fg, fontFamily: stack(theme, 'mono'), fontSize: u * 0.023, lineHeight: 1.3}}>
        <span style={{...truncate, textTransform: 'uppercase', letterSpacing: '0.08em'}}>{series.name}</span>
        <span style={{...truncate, opacity: 0.8}}>{right}</span>
      </div>}
      {series.progress && <div style={{display: 'flex', gap: u * 0.008, marginTop: showText ? u * 0.012 : 0}}>
        {sceneStarts.map((a, i) => {
          const length = bounds[i + 1] - a;
          const fill = Math.min(1, Math.max(0, (frame - a) / Math.max(1, length)));
          return <div key={a} style={{flex: length, height: Math.max(2, u * 0.0035), backgroundColor: theme.muted + '55',
            borderRadius: 4, overflow: 'hidden'}}>
            <div style={{width: `${fill * 100}%`, height: '100%', backgroundColor: theme.accent}} />
          </div>;
        })}
      </div>}
    </div>
  );
};
