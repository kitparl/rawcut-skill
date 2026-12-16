import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';

const SIZE = {s: 34, m: 46, l: 62};

/** Plain explanatory line(s) in the body face. */
export const Text: ElementComponent = ({props, theme, unit}) => {
  const size = SIZE[(props.size as keyof typeof SIZE) ?? 'm'] * unit;
  const align = (props.align as 'left' | 'center') ?? 'center';
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center',
      justifyContent: align === 'left' ? 'flex-start' : 'center'}}>
      <div style={{fontFamily: stack(theme, 'body'), fontWeight: 500, fontSize: size, lineHeight: 1.25, color: theme.fg,
        textAlign: align, letterSpacing: -size * 0.01}}>{String(props.text ?? '')}</div>
    </div>
  );
};
