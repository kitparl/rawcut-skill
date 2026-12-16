import React from 'react';
import {Composition} from 'remotion';
import {Explainer} from './Explainer';
import type {ExplainerProps} from './types';
import {Gallery, type GalleryProps} from './Gallery';

const defaults: ExplainerProps = {
  theme: 'neon-hud',
  fps: 30,
  width: 1080,
  height: 1920,
  durationInFrames: 90,
  scenes: [],
  captions: [],
};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="Explainer"
      component={Explainer as unknown as React.FC<Record<string, unknown>>}
      defaultProps={defaults as unknown as Record<string, unknown>}
      durationInFrames={defaults.durationInFrames}
      fps={defaults.fps}
      width={defaults.width}
      height={defaults.height}
      calculateMetadata={({props}) => {
        const p = props as unknown as ExplainerProps;
        return {durationInFrames: p.durationInFrames, fps: p.fps, width: p.width, height: p.height};
      }}
    />
    <Composition
      id="Gallery"
      component={Gallery as unknown as React.FC<Record<string, unknown>>}
      defaultProps={{theme: 'neon-hud', fps: 30, width: 1080, height: 1920, durationInFrames: 30, items: []} as unknown as Record<string, unknown>}
      durationInFrames={30}
      fps={30}
      width={1080}
      height={1920}
      calculateMetadata={({props}) => {
        const p = props as unknown as GalleryProps;
        return {durationInFrames: p.durationInFrames, fps: p.fps, width: p.width, height: p.height};
      }}
    />
  </>
);
