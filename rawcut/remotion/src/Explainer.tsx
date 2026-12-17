import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ExplainerProps} from './types';
import {loadFonts} from './fonts';
import {getTheme, stack} from './themes';
import {StateBackdrop} from './components/StateBackdrop';
import {SeriesFrame} from './components/SeriesFrame';
import {SceneTitle} from './components/SceneTitle';
import {Captions} from './components/Captions';
import {Element} from './components/Element';
import './components/register';

loadFonts();

const BACK = new Set(['weather', 'place']);
const DEFAULT_SAFE = {x: 0.06, y: 0.11, w: 0.81, h: 0.68};

export const Explainer: React.FC<ExplainerProps & {accent?: string | null; safe?: {x: number; y: number; w: number; h: number}}> = (p) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const theme = getTheme(p.theme, p.accent, p.typePack);
  const safe = p.safe ?? DEFAULT_SAFE;
  const scene = p.scenes.find((s) => frame >= s.from && frame < s.to);
  const labelled = scene?.elements.some((e) => (e as {illustrative?: boolean}).illustrative && frame >= e.inF && frame < e.outF);
  return (
    <AbsoluteFill style={{backgroundColor: theme.bg, fontSynthesis: 'none'}}>
      <StateBackdrop theme={theme} scenes={p.scenes} />
      {/* world layers (weather, place) sit behind everything else in the scene */}
      {scene && [...scene.elements].sort((a, b) => (BACK.has(b.type) ? 1 : 0) - (BACK.has(a.type) ? 1 : 0))
        .map((e) => <Element key={e.id} el={e} theme={theme} />)}
      <SeriesFrame theme={theme} safe={safe} series={p.series} sceneStarts={p.scenes.map((s) => s.from)} />
      <SceneTitle theme={theme} safe={safe} scene={scene} />
      {labelled ? (
        <div style={{position: 'absolute', right: (1 - safe.x - safe.w) * width, top: (safe.y + 0.105) * height,
          fontFamily: stack(theme, 'mono'), fontSize: width * 0.017, color: theme.muted, letterSpacing: width * 0.002}}>
          ILLUSTRATIVE
        </div>
      ) : null}
      <Captions theme={theme} band={p.captionBand} cues={p.captions} />
    </AbsoluteFill>
  );
};
