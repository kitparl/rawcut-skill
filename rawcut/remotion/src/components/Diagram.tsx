import React from 'react';
import type {ElementComponent} from './contract';
import {IconGlyph} from './DotIcon';
import {glow, stack, stateColor} from '../themes';
import {ramp} from '../timing';

type Node = {id: string; label: string; sub?: string; icon?: string; state?: string; at: [number, number]; inF?: number};
type Edge = {from: string; to: string; label?: string; packets?: number; dashed?: boolean; state?: string; inF?: number};

/** Node/arrow diagram that builds step by step; edges draw on, then packets flow along them. */
export const Diagram: ElementComponent = ({props, theme, box, el, frame, unit}) => {
  const nodes = (props.nodes as Node[]) ?? [];
  const edges = (props.edges as Edge[]) ?? [];
  const cols = Math.max(1, ...nodes.map((n) => n.at[0] + 1));
  const rows = Math.max(1, ...nodes.map((n) => n.at[1] + 1));
  const cw = box.w / Math.max(cols, 2), ch = box.h / Math.max(rows, 2);
  const ox = (box.w - cw * cols) / 2, oy = (box.h - ch * rows) / 2;
  const tile = Math.min(cw, ch) * 0.52;
  const pos = (n: Node) => ({x: ox + cw * (n.at[0] + 0.5), y: oy + ch * (n.at[1] + 0.5) - tile * 0.12});
  const appear: Record<string, number> = {};
  nodes.forEach((n, i) => (appear[n.id] = n.inF ?? el.inF + 4 + i * 8));
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const colOf = (s?: string) => (!s || s === 'neutral' ? (theme.name === 'mono-dot' ? theme.fg : theme.accent) : stateColor(theme, s));
  const lw = 3 * unit;
  return (
    <div style={{width: '100%', height: '100%', position: 'relative'}}>
      <svg width={box.w} height={box.h} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
        {edges.map((e, i) => {
          const a = byId[e.from], b = byId[e.to];
          const start = e.inF ?? Math.max(appear[e.from], appear[e.to]) + 6;
          if (frame < start) return null;
          const pa = pos(a), pb = pos(b);
          const dx = pb.x - pa.x, dy = pb.y - pa.y, len = Math.hypot(dx, dy) || 1;
          const r = tile * 0.62;
          const x1 = pa.x + (dx / len) * r, y1 = pa.y + (dy / len) * r, x2 = pb.x - (dx / len) * r, y2 = pb.y - (dy / len) * r;
          const L = Math.hypot(x2 - x1, y2 - y1);
          const t = ramp(frame, start, 10);
          const col = colOf(e.state);
          const ang = Math.atan2(y2 - y1, x2 - x1);
          const ah = 14 * unit;
          const n = e.packets ?? 0;
          return (
            <g key={i}>
              <line x1={x1} y1={y1} x2={x1 + (x2 - x1) * t} y2={y1 + (y2 - y1) * t} stroke={col} strokeWidth={lw}
                strokeOpacity={0.85} strokeDasharray={e.dashed ? `${10 * unit} ${8 * unit}` : undefined}
                style={{filter: theme.glow > 0 ? `drop-shadow(0 0 ${6 * unit}px ${col})` : 'none'}} />
              {t >= 1 ? (
                <polygon fill={col} points={[
                  [x2, y2], [x2 - ah * Math.cos(ang - 0.45), y2 - ah * Math.sin(ang - 0.45)],
                  [x2 - ah * Math.cos(ang + 0.45), y2 - ah * Math.sin(ang + 0.45)]].map((p) => p.join(',')).join(' ')} />
              ) : null}
              {t >= 1 && n > 0 ? Array.from({length: n}).map((_, j) => {
                const u = (((frame - start - 10) / 30 + j / n) % 1 + 1) % 1;
                return <circle key={j} cx={x1 + (x2 - x1) * u} cy={y1 + (y2 - y1) * u} r={6 * unit} fill={col}
                  style={{filter: theme.glow > 0 ? `drop-shadow(0 0 ${8 * unit}px ${col})` : 'none'}} />;
              }) : null}
              {e.label && t >= 1 ? (
                <foreignObject x={(x1 + x2) / 2 - 140 * unit} y={(y1 + y2) / 2 - 24 * unit} width={280 * unit} height={48 * unit}>
                  <div style={{display: 'flex', justifyContent: 'center'}}>
                    <span style={{padding: `${4 * unit}px ${12 * unit}px`, borderRadius: 8 * unit, backgroundColor: theme.bg,
                      border: `${1.4 * unit}px solid ${col}88`, color: col, fontFamily: stack(theme, 'mono'), fontSize: 20 * unit,
                      whiteSpace: 'nowrap'}}>{e.label}</span>
                  </div>
                </foreignObject>
              ) : null}
            </g>
          );
        })}
      </svg>
      {nodes.map((nd) => {
        if (frame < appear[nd.id]) return null;
        const t = ramp(frame, appear[nd.id], 9);
        const p = pos(nd);
        const col = colOf(nd.state);
        return (
          <div key={nd.id} style={{position: 'absolute', left: p.x - tile * 0.8, top: p.y - tile / 2, width: tile * 1.6,
            display: 'flex', flexDirection: 'column', alignItems: 'center', opacity: t, transform: `scale(${0.85 + 0.15 * t})`}}>
            <div style={{width: tile, height: tile, borderRadius: theme.radius * unit, display: 'flex', alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: theme.name === 'neon-hud' ? theme.panel : 'transparent',
              border: theme.name === 'neon-hud' ? `${2 * unit}px solid ${col}AA` : 'none',
              boxShadow: theme.name === 'neon-hud' ? glow(theme, `${col}66`, 14) : 'none'}}>
              {nd.icon ? <IconGlyph name={nd.icon} size={tile * (theme.name === 'mono-dot' ? 0.95 : 0.56)} color={col} theme={theme} />
                : <div style={{width: tile * 0.3, height: tile * 0.3, borderRadius: 99, backgroundColor: col}} />}
            </div>
            <div style={{marginTop: 10 * unit, fontFamily: stack(theme, 'mono'), fontSize: 28 * unit, color: theme.fg,
              textTransform: 'uppercase', letterSpacing: 2 * unit, textAlign: 'center', whiteSpace: 'nowrap'}}>{nd.label}</div>
            {nd.sub ? <div style={{fontFamily: stack(theme, 'mono'), fontSize: 19 * unit, color: theme.muted}}>{nd.sub}</div> : null}
          </div>
        );
      })}
    </div>
  );
};
