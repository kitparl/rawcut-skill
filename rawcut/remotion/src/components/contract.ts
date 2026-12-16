import type React from 'react';
import type {ElementProps} from '../types';
import type {Theme} from '../themes';

/** Every element component gets this and draws only inside `box` (pixels, composition space). */
export type ElementCtx = {
  el: ElementProps;
  props: Record<string, unknown>;
  theme: Theme;
  box: {x: number; y: number; w: number; h: number};
  tIn: number; // 0..1 entrance progress
  tOut: number; // 0..1 exit progress
  frame: number;
  fps: number;
  unit: number; // 1/1000 of composition width: size everything in units so scale is consistent
};

export type ElementComponent = React.FC<ElementCtx>;
