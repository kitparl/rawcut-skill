import React from 'react';
import type {ElementComponent} from './contract';

/** Fallback for a type with no component yet: a theme panel with the type name. */
export const Placeholder: ElementComponent = ({el, theme, unit}) => (
  <div style={{width: '100%', height: '100%', borderRadius: theme.radius * unit, backgroundColor: theme.panel,
    border: `${2 * unit}px solid ${theme.panelBorder}`, color: theme.muted, display: 'flex', alignItems: 'center',
    justifyContent: 'center', fontFamily: theme.fonts.mono, fontSize: 28 * unit}}>
    {el.type}
  </div>
);
