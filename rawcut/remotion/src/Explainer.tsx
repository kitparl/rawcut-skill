import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {ramp} from './timing';
import type {ExplainerProps, Scene} from './types';
import {loadFonts} from './fonts';
import {getTheme, stack} from './themes';
import {StateBackdrop} from './components/StateBackdrop';
import {SeriesFrame} from './components/SeriesFrame';
import {SceneTitle} from './components/SceneTitle';
import {Captions} from './components/Captions';
import {Element} from './components/Element';
import './components/register';

loadFonts();

// Camera movement stays within the incoming scene. The VO, elements and captions keep their frame numbers.
const camera = (scene: Scene, frame: number, fps: number, u: number) => {
  const amount = 1 - ramp(frame, scene.from, Math.min(0.32 * fps, (scene.to - scene.from) / 3));
  switch (scene.transition) {
    case 'slide': return `translateX(${u * 0.06 * amount}px)`;
    case 'push': return `scale(${1 - 0.075 * amount})`;
    case 'pull': return `scale(${1 + 0.075 * amount})`;
    default: return 'none';
  }
};
const DEFAULT_SAFE = {x: 0.06, y: 0.11, w: 0.81, h: 0.68};

export const Explainer: React.FC<ExplainerProps & {accent?: string | null; safe?: {x: number; y: number; w: number; h: number}}> = (p) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const u = Math.min(width, height);
  const theme = getTheme(p.theme, p.accent, p.typePack);
  const safe = p.safe ?? DEFAULT_SAFE;
  const scene = p.scenes.find((s) => frame >= s.from && frame < s.to);
  const labelled = scene?.elements.some((e) => e.illustrative && frame >= e.inF && frame < e.outF);
  return (
    <AbsoluteFill style={{backgroundColor: theme.bg, fontSynthesis: 'none'}}>
      <StateBackdrop theme={theme} scenes={p.scenes} />
      {scene?.elements.filter(e => e.background).map(e => <Element key={e.id} el={e} theme={theme} />)}
      {scene?.elements.some(e => e.background && frame >= e.inF && frame < e.outF) && (
        <AbsoluteFill style={{background: `linear-gradient(${theme.bg}99, transparent 35%, transparent 58%, ${theme.bg}bb 80%)`}} />
      )}
      {scene && <AbsoluteFill style={{transform: camera(scene, frame, fps, u)}}>
        {scene.elements.filter(e => !e.background).sort((a, b) => Number(b.type === 'place') - Number(a.type === 'place'))
          .map(e => <Element key={e.id} el={e} theme={theme} />)}
      </AbsoluteFill>}
      <SeriesFrame theme={theme} safe={safe} series={p.series} sceneStarts={p.scenes.map((s) => s.from)} />
      <SceneTitle theme={theme} safe={safe} scene={scene} />
      {labelled ? (
        <div style={{position: 'absolute', right: (1 - safe.x - safe.w) * width, top: (scene?.labelY ?? safe.y + 0.105) * height,
          fontFamily: stack(theme, 'mono'), fontSize: u * 0.021, color: theme.fg, opacity: 0.75, letterSpacing: u * 0.002}}>
          ILLUSTRATIVE
        </div>
      ) : null}
      <Captions theme={theme} band={p.captionBand} cues={p.captions} />
    </AbsoluteFill>
  );
};
