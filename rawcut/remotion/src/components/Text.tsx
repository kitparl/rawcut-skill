import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';

const SIZE = {s: 40, m: 58, l: 80};

/** Plain explanatory line(s) in the body face. */
export const Text: ElementComponent = ({props, theme, unit, box}) => {
  const preferred = (SIZE[props.size as keyof typeof SIZE] ?? SIZE.m) * unit;
  const text = String(props.text ?? '');
  const longest = Math.max(1, ...text.split(/\s+/).map(word => word.length));
  const size = Math.min(preferred, box.h / 1.25, box.w / (longest * 0.65),
    Math.sqrt(box.w * box.h / Math.max(1, text.length)));
  const align = (props.align as 'left' | 'center') ?? 'center';
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center',
      justifyContent: align === 'left' ? 'flex-start' : 'center'}}>
      <div style={{fontFamily: stack(theme, 'body'), fontWeight: 500, fontSize: size, lineHeight: 1.25, color: theme.fg,
        textAlign: align, letterSpacing: -size * 0.01}}>{text}</div>
    </div>
  );
};
