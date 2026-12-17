import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {ElementProps} from '../types';
import {progress} from '../timing';
import type {Theme} from '../themes';
import {componentFor} from './index';

/** Positions an element in its box and applies the generic enter/exit motion. */
export const Element: React.FC<{el: ElementProps; theme: Theme}> = ({el, theme}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const {visible, tIn, tOut} = progress(frame, el.inF, el.outF, el.enter, el.exit, fps);
  if (!visible) return null;
  const unit = width / 1000;
  const box = {x: el.box.x * width, y: el.box.y * height, w: el.box.w * width, h: el.box.h * height};
  let opacity = 1, dy = 0, scale = 1;
  if (el.enter === 'fade' || el.enter === 'rise' || el.enter === 'pop') opacity = tIn;
  if (el.enter === 'rise') dy = (1 - tIn) * 40 * unit;
  if (el.enter === 'pop') scale = 0.86 + 0.14 * tIn;
  if (el.exit === 'fade' || el.exit === 'sink' || el.exit === 'pop') opacity *= 1 - tOut;
  if (el.exit === 'sink') dy += tOut * 40 * unit;
  if (el.exit === 'pop') scale *= 1 - 0.1 * tOut;
  const C = componentFor(el.type === 'custom' ? String(el.props.component_key ?? '') : el.type);
  return (
    <div style={{position: 'absolute', left: box.x, top: box.y, width: box.w, height: box.h, opacity,
      transform: `translateY(${dy}px) scale(${scale})`}}>
      <C el={el} props={el.props} theme={theme} box={box} tIn={tIn} tOut={tOut} frame={frame} fps={fps} unit={unit} />
    </div>
  );
};
