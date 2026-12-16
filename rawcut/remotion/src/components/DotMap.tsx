import React from 'react';
import WORLD from '../data/worldDots.json';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {ramp} from '../timing';

type Pin = {lon: number; lat: number; label?: string; sub?: string; inF?: number};
const DOTS = (WORLD as unknown as {dots: [number, number][]; step: number}).dots;
const LAT0 = -58, LAT1 = 84;
const R = 7; // highlight radius in degrees

/** Dot-matrix world map (equirectangular); pins light up nearby land dots and show a label card. */
export const DotMap: ElementComponent = ({props, theme, box, el, frame, unit}) => {
  const pins = (props.highlight as Pin[]) ?? [];
  const aspect = 360 / (LAT1 - LAT0);
  const w = Math.min(box.w, box.h * aspect), h = w / aspect;
  const ox = (box.w - w) / 2, oy = (box.h - h) / 2;
  const X = (lon: number) => ox + ((lon + 180) / 360) * w;
  const Y = (lat: number) => oy + ((LAT1 - lat) / (LAT1 - LAT0)) * h;
  const r = Math.max(0.8, (w / 360) * 0.95);
  const on = pins.map((p, k) => ramp(frame, p.inF ?? el.inF + 6 + k * 10, 12));
  return (
    <div style={{width: '100%', height: '100%', position: 'relative'}}>
      <svg width={box.w} height={box.h} style={{position: 'absolute', inset: 0}}>
        {DOTS.map(([lon, lat], i) => {
          let hot = 0;
          pins.forEach((p, k) => {
            const d = Math.hypot(lon - p.lon, lat - p.lat);
            if (d < R) hot = Math.max(hot, on[k] * (1 - d / R));
          });
          return <circle key={i} cx={X(lon)} cy={Y(lat)} r={r * (1 + hot * 0.5)}
            fill={hot > 0.05 ? theme.accent : theme.fg} fillOpacity={hot > 0.05 ? 0.4 + 0.6 * hot : 0.22} />;
        })}
        {pins.map((p, k) => on[k] > 0 ? (
          <g key={k}>
            <circle cx={X(p.lon)} cy={Y(p.lat)} r={(8 + 26 * ((frame / 30 + k * 0.37) % 1)) * unit} fill="none"
              stroke={theme.accent} strokeOpacity={on[k] * (1 - ((frame / 30 + k * 0.37) % 1))} strokeWidth={2 * unit} />
            <circle cx={X(p.lon)} cy={Y(p.lat)} r={7 * unit} fill={theme.accent} fillOpacity={on[k]} />
          </g>
        ) : null)}
      </svg>
      {pins.map((p, k) => (p.label && on[k] > 0 ? (
        <div key={k} style={{position: 'absolute', left: Math.min(X(p.lon) + 14 * unit, box.w - 300 * unit), top: Y(p.lat) + 16 * unit,
          opacity: on[k], padding: `${10 * unit}px ${16 * unit}px`, borderRadius: 12 * unit, backgroundColor: theme.panel,
          border: `${1.4 * unit}px solid ${theme.panelBorder}`, whiteSpace: 'nowrap'}}>
          <div style={{fontFamily: stack(theme, 'body'), fontWeight: 700, fontSize: 28 * unit, color: theme.fg}}>{p.label}</div>
          {p.sub ? <div style={{fontFamily: stack(theme, 'mono'), fontSize: 19 * unit, color: theme.muted}}>{p.sub}</div> : null}
        </div>
      ) : null))}
    </div>
  );
};
