import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {Box, CaptionCue} from '../types';
import {stack, type Theme} from '../themes';

/** Karaoke captions: spoken words in fg, upcoming words muted at 45%. One cue (≤32 chars, ≤2 lines) at a time. */
export const Captions: React.FC<{theme: Theme; band?: Box | null; cues: CaptionCue[]}> = ({theme, band, cues}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  if (!band) return null;
  const cue = cues.find((c) => frame >= c.inF && frame < c.outF);
  if (!cue) return null;
  return (
    <div style={{position: 'absolute', left: band.x * width, top: band.y * height, width: band.w * width,
      height: band.h * height, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center'}}>
      <div style={{fontFamily: stack(theme, 'body'), fontWeight: 700, fontSize: width * 0.05, lineHeight: 1.18,
        letterSpacing: -width * 0.0005, textShadow: '0 2px 12px rgba(0,0,0,0.85)'}}>
        {cue.words.map((w, i) => {
          const spoken = frame >= w.inF;
          return (
            <span key={i} style={{color: spoken ? theme.fg : theme.muted, opacity: spoken ? 1 : 0.45}}>
              {w.text}{i < cue.words.length - 1 ? ' ' : ''}
            </span>
          );
        })}
      </div>
    </div>
  );
};
