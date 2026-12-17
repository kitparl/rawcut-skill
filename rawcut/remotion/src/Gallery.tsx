import React from 'react';
import {AbsoluteFill} from 'remotion';
import type {Box, ElementProps} from './types';
import {loadFonts} from './fonts';
import {getTheme} from './themes';
import {StateBackdrop} from './components/StateBackdrop';
import {Element} from './components/Element';
import './components/register';

loadFonts();

export type GalleryItem = {id: string; type: string; props?: Record<string, unknown>; slot?: Box | string; enter?: string;
  state?: 'neutral' | 'problem' | 'solution'};
export type GalleryProps = {theme: string; fps: number; width: number; height: number; durationInFrames: number;
  items: GalleryItem[]; block?: number; typePack?: string};

const CENTER: Box = {x: 0.06, y: 0.24, w: 0.81, h: 0.44};
export const BLOCK = 30;

/** Component review sheet: item k is on screen for frames [k*block, (k+1)*block) (block defaults to 30). */
export const Gallery: React.FC<GalleryProps> = (p) => {
  const theme = getTheme(p.theme, null, p.typePack);
  const B = p.block ?? BLOCK;
  const els: ElementProps[] = p.items.map((it, k) => ({
    id: it.id, type: it.type, props: it.props ?? {}, box: typeof it.slot === 'object' && it.slot ? it.slot : CENTER,
    inF: k * B, outF: (k + 1) * B, enter: it.enter ?? 'fade', exit: 'none',
    ...(it.state ? {state: it.state} : {state: 'neutral'}),
  } as ElementProps));
  return (
    <AbsoluteFill style={{backgroundColor: theme.bg, fontSynthesis: 'none'}}>
      <StateBackdrop theme={theme} scenes={[{id: 'g', from: 0, to: p.durationInFrames, state: 'neutral', elements: []}]} />
      {els.map((e) => <Element key={e.id} el={e} theme={theme} />)}
    </AbsoluteFill>
  );
};
