import React from 'react';
import type {Theme} from '../themes';
import {glow, stack} from '../themes';
import {ramp} from '../timing';

/** Card surface shared by UI mocks: theme panel, hairline border, soft neon edge on neon-hud. */
export const Panel: React.FC<{theme: Theme; unit: number; style?: React.CSSProperties; children?: React.ReactNode;
  accent?: string}> = ({theme, unit, style, children, accent}) => (
  <div style={{backgroundColor: theme.panel, border: `${1.6 * unit}px solid ${accent ? `${accent}88` : theme.panelBorder}`,
    borderRadius: theme.radius * unit, boxShadow: theme.glow > 0 ? `0 0 ${28 * unit}px ${(accent ?? theme.accent)}22, inset 0 0 ${40 * unit}px rgba(0,0,0,0.35)`
      : `0 ${18 * unit}px ${50 * unit}px rgba(0,0,0,0.6)`, overflow: 'hidden', ...style}}>
    {children}
  </div>
);

export const Mono: React.FC<{theme: Theme; size: number; color?: string; style?: React.CSSProperties; children?: React.ReactNode}> =
  ({theme, size, color, style, children}) => (
    <span style={{fontFamily: stack(theme, 'mono'), fontSize: size, color: color ?? theme.muted, letterSpacing: size * 0.06,
      ...style}}>{children}</span>
  );

/** Stagger helper: item k appears `gap` frames after the previous, starting at `start`. */
export const stagger = (frame: number, start: number, k: number, gap: number, len = 8): number =>
  ramp(frame, start + k * gap, len);

export const textGlow = (theme: Theme, color: string, px = 16) => (theme.glow > 0 ? glow(theme, color, px) : 'none');

/** Window chrome dots (macOS-style) used by browser/code/terminal cards. */
export const Dots: React.FC<{unit: number}> = ({unit}) => (
  <div style={{display: 'flex', gap: 8 * unit}}>
    {['#FF5F57', '#FEBC2E', '#28C840'].map((c) => (
      <div key={c} style={{width: 13 * unit, height: 13 * unit, borderRadius: 99, backgroundColor: c, opacity: 0.85}} />
    ))}
  </div>
);
