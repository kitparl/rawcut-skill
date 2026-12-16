import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {ramp} from '../timing';

type Pt = {x: string | number; y: number};

/** Line chart that draws left to right; last point labelled with its value. */
export const LineChart: ElementComponent = ({props, theme, box, el, frame, fps, unit}) => {
  const pts = (props.points as Pt[]) ?? [];
  const title = props.title ? String(props.title) : '';
  const top = title ? 70 * unit : 20 * unit, bottom = 50 * unit, side = 60 * unit;
  const W = box.w - 2 * side, H = box.h - top - bottom;
  const ys = pts.map((p) => p.y);
  const lo = Math.min(...ys), hi = Math.max(...ys), pad = (hi - lo || 1) * 0.25;
  const X = (i: number) => side + (W * i) / Math.max(1, pts.length - 1);
  const Y = (y: number) => top + H - ((y - (lo - pad)) / (hi - lo + 2 * pad)) * H;
  const t = ramp(frame, el.inF + 4, Math.round(fps * 1.1));
  const reach = t * (pts.length - 1);
  const k = Math.floor(reach);
  const vis = pts.slice(0, k + 1).map((p, i) => [X(i), Y(p.y)]);
  if (k < pts.length - 1) {
    const f = reach - k;
    vis.push([X(k) + (X(k + 1) - X(k)) * f, Y(pts[k].y) + (Y(pts[k + 1].y) - Y(pts[k].y)) * f]);
  }
  const last = pts[pts.length - 1];
  return (
    <div style={{width: '100%', height: '100%', position: 'relative'}}>
      {title ? <div style={{position: 'absolute', left: side, top: 0, fontFamily: stack(theme, 'display'), fontWeight: 600,
        fontSize: 36 * unit, color: theme.fg}}>{title}</div> : null}
      <svg width={box.w} height={box.h} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
        <line x1={side} y1={top + H} x2={side + W} y2={top + H} stroke={theme.muted} strokeOpacity={0.4} strokeWidth={1.5 * unit} />
        <polyline points={vis.map((p) => p.join(',')).join(' ')} fill="none" stroke={theme.accent} strokeWidth={4 * unit}
          strokeLinejoin="round" strokeLinecap="round" style={{filter: theme.glow > 0 ? `drop-shadow(0 0 ${6 * unit}px ${theme.accent})` : 'none'}} />
        {pts.map((p, i) => (i <= reach ? <circle key={i} cx={X(i)} cy={Y(p.y)} r={7 * unit} fill={theme.bg} stroke={theme.accent}
          strokeWidth={3 * unit} /> : null))}
        {pts.map((p, i) => (
          <text key={`x${i}`} x={X(i)} y={top + H + 36 * unit} textAnchor="middle" fill={theme.muted}
            style={{fontFamily: stack(theme, 'mono'), fontSize: 20 * unit}}>{String(p.x)}</text>
        ))}
        {t >= 1 ? (
          <text x={X(pts.length - 1)} y={Y(last.y) - 22 * unit} textAnchor="end" fill={theme.fg}
            style={{fontFamily: stack(theme, 'display'), fontWeight: 700, fontSize: 32 * unit}}>
            {last.y.toLocaleString('en-IN')}{props.unit ? ` ${String(props.unit)}` : ''}</text>
        ) : null}
      </svg>
    </div>
  );
};
