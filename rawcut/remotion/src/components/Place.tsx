import React from 'react';
import type {ElementComponent} from './contract';
import {IconGlyph} from './DotIcon';
import {stack} from '../themes';
import {seeded} from './rand';
import {ramp} from '../timing';

/** A place backdrop: a city skyline of buildings, or one landmark icon (office, shop, home…), plus a label. */
export const Place: ElementComponent = ({props, theme, box, el, frame, unit}) => {
  const kind = String(props.kind ?? 'city');
  const col = theme.name === 'mono-dot' ? theme.fg : theme.accent;
  const labelH = props.label ? 60 * unit : 0;
  const H = box.h - labelH;
  const iconSize = Math.min(H, box.w) * 0.55;
  const label = props.label ? (
    <div style={{position: 'absolute', left: 0, right: 0, height: labelH,
      ...(kind === 'city' ? {bottom: 0} : {top: (H - iconSize) / 2 + iconSize + 8 * unit}), display: 'flex', alignItems: 'center',
      justifyContent: 'center', fontFamily: stack(theme, 'mono'), fontSize: 28 * unit, color: theme.fg, letterSpacing: 3 * unit,
      textTransform: 'uppercase'}}>{String(props.label)}</div>
  ) : null;
  if (kind !== 'city') {
    const size = iconSize;
    return (
      <div style={{width: '100%', height: '100%', position: 'relative'}}>
        <div style={{position: 'absolute', left: (box.w - size) / 2, top: (H - size) / 2}}>
          <IconGlyph name={kind} size={size} color={col} theme={theme} />
        </div>
        {label}
      </div>
    );
  }
  const r = seeded(`${el.id}:city`);
  const n = 11;
  const w = box.w / n;
  const towers = Array.from({length: n}, (_, i) => ({h: H * (0.35 + 0.6 * r()), win: Math.floor(r() * 7), i}));
  return (
    <div style={{width: '100%', height: '100%', position: 'relative'}}>
      <svg width={box.w} height={H} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
        {towers.map((tw) => {
          const t = ramp(frame, el.inF + tw.i * 2, 8);
          const x = tw.i * w + w * 0.08, hh = tw.h * t;
          const rows = Math.floor(hh / (18 * unit));
          return (
            <g key={tw.i}>
              <rect x={x} y={H - hh} width={w * 0.84} height={hh} fill={theme.name === 'neon-hud' ? theme.panel : '#0A0A0B'}
                stroke={col} strokeOpacity={0.45} strokeWidth={1.4 * unit} />
              {Array.from({length: rows}, (_, j) =>
                Array.from({length: 3}, (_, c) => ((j * 3 + c + tw.win) % 5 === 0 ? (
                  <rect key={`${j}-${c}`} x={x + w * (0.16 + c * 0.24)} y={H - hh + 10 * unit + j * 18 * unit} width={w * 0.12}
                    height={7 * unit} fill={col} fillOpacity={0.55 + 0.3 * Math.sin(frame * 0.05 + j + c)} />
                ) : null)),
              )}
            </g>
          );
        })}
        <line x1={0} y1={H} x2={box.w} y2={H} stroke={col} strokeOpacity={0.6} strokeWidth={2 * unit} />
      </svg>
      {label}
    </div>
  );
};
