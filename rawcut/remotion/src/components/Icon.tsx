import React from 'react';
import type {ElementComponent} from './contract';
import {IconGlyph} from './DotIcon';
import {stateColor} from '../themes';
import {Mono} from './ui';

export const Icon: ElementComponent = ({props, theme, box, el, unit}) => {
  const st = el.state ?? 'neutral';
  const col = st === 'neutral' ? (theme.name === 'mono-dot' ? theme.fg : theme.accent) : stateColor(theme, st);
  const size = Math.min(box.w, box.h * (props.label ? 0.72 : 0.95));
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
      <IconGlyph name={String(props.name)} size={size} color={col} theme={theme} />
      {props.label ? <Mono theme={theme} size={28 * unit} style={{marginTop: 10 * unit, textTransform: 'lowercase'}}>{String(props.label)}</Mono> : null}
    </div>
  );
};
