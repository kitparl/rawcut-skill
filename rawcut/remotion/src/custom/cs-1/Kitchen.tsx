import React from 'react';
import type {ElementComponent} from '../../components/contract';
import {stack, glow} from '../../themes';
import {ramp} from '../../timing';

/**
 * Restaurant-kitchen analogy for multitasking / multithreading / multiprocessing.
 * props.mode: 'multitask' | 'thread' | 'process'. Beat times are in seconds (voice time), converted with fps.
 *   multitask: stations[{glyph,label,t}], focus[{t, i}] (chef attends station i), switch_t, switch_end
 *   thread:    stations[{glyph,label,t}] (one per chef), chefs_t, process_t, threads_t, shared_t
 *   process:   kitchens_t, chefs_t, ingredients_t, equipment_t, parallel_t, name_t
 */

type Box = {x: number; y: number; w: number; h: number};

const G: Record<string, string> = {
  chef: '<path d="M7 9.2c-1.9 0-3-1.3-3-2.8 0-1.6 1.4-2.9 3.1-2.7C7.6 2.4 8.9 1.5 12 1.5s4.4.9 4.9 2.2c1.7-.2 3.1 1.1 3.1 2.7 0 1.5-1.1 2.8-3 2.8"/><path d="M7 9.2h10v1.6H7z"/><circle cx="12" cy="14" r="3"/><path d="M5.5 23c.6-3.4 3.2-5.6 6.5-5.6s5.9 2.2 6.5 5.6"/>',
  pizza: '<circle cx="12" cy="12" r="9"/><path d="M12 3v18M3.6 8.5l16.8 7M3.6 15.5l16.8-7"/><circle cx="8.5" cy="11" r="1"/><circle cx="15" cy="9" r="1"/><circle cx="14" cy="15.5" r="1"/>',
  pasta: '<path d="M3 12h18c0 4.4-4 8-9 8s-9-3.6-9-8z"/><path d="M6 12c0-2 1.5-2 1.5-4S9 6 9 4M10.5 12c0-2 1.5-2 1.5-4s1.5-2 1.5-4M15 12c0-2 1.5-2 1.5-4"/>',
  coffee: '<path d="M4 9h12v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M16 11h1.5a2.5 2.5 0 0 1 0 5H16"/><path d="M8 2.5c0 1.5 1.2 1.5 1.2 3S8 7 8 7M12 2.5c0 1.5 1.2 1.5 1.2 3S12 7 12 7"/>',
  dough: '<ellipse cx="12" cy="15" rx="8" ry="4.5"/><path d="M2 8.5l20-3"/><path d="M2.3 6.6l.5 3.6M21.2 3.8l.5 3.6"/>',
  topping: '<path d="M3 15h18"/><path d="M4 15a8 6 0 0 0 16 0"/><circle cx="8" cy="11.5" r="1.6"/><circle cx="12.5" cy="9.5" r="1.6"/><circle cx="16" cy="12" r="1.6"/><path d="M10 6l1-2M14.5 6.5l1.5-1.5"/>',
  oven: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 8h18"/><rect x="6" y="11" width="12" height="7" rx="1"/><circle cx="7" cy="5.5" r=".8"/><circle cx="10" cy="5.5" r=".8"/><path d="M10.5 16.5c-1-1.2.5-2 0-3.2 1.5.7 2.3 1.8 1.9 3.2M13 16.5c.4-.8 0-1.4.6-2"/>',
  pantry: '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M4 9h16M4 15h16"/><circle cx="8" cy="6" r="1.2"/><circle cx="12" cy="6" r="1.2"/><rect x="7" y="11" width="3" height="2.5"/><rect x="12" y="11" width="4" height="2.5"/><path d="M8 18h8"/>',
  basket: '<path d="M3 10h18l-2 10H5z"/><path d="M7 10l3-6M17 10l-3-6"/><path d="M9 14v3M12 14v3M15 14v3"/>',
};

const Glyph: React.FC<{name: string; size: number; color: string; g: number; sw?: number}> = ({name, size, color, g, sw = 1.5}) => (
  <svg width={size} height={size} viewBox="0 0 24 24" style={{overflow: 'visible', display: 'block',
    filter: g > 0 ? `drop-shadow(0 0 ${size * 0.05 * g}px ${color})` : 'none'}}>
    <g fill="none" stroke={color} strokeWidth={sw} strokeLinecap="round" strokeLinejoin="round"
      dangerouslySetInnerHTML={{__html: G[name] ?? G.chef}} />
  </svg>
);

const Kitchen: ElementComponent = ({props, theme, box, frame, fps, unit}) => {
  const mode = String(props.mode ?? 'multitask');
  const F = (t: unknown) => Math.round(Number(t ?? 0) * fps);
  const at = (t: unknown, len = 8) => ramp(frame, F(t), len);
  const mono = stack(theme, 'mono');
  const disp = stack(theme, 'display');
  const A = theme.accent;
  const g = theme.glow;
  const {w: W, h: H} = box;

  const chip = (text: string, color: string, size: number, o = 1): React.ReactNode => (
    <span style={{fontFamily: mono, fontSize: size, letterSpacing: size * 0.12, color, opacity: o, textTransform: 'uppercase',
      border: `${2 * unit}px solid ${color}`, borderRadius: 999, padding: `${size * 0.25}px ${size * 0.7}px`,
      background: theme.bg, whiteSpace: 'nowrap', textShadow: glow(theme, color, 10)}}>{text}</span>
  );

  const abs = (b: Box, child: React.ReactNode, extra: React.CSSProperties = {}, key?: React.Key) => (
    <div key={key} style={{position: 'absolute', left: b.x, top: b.y, width: b.w, height: b.h, ...extra}}>{child}</div>
  );

  // ---------------------------------------------------------------- multitask: 1 chef, 3 stations
  if (mode === 'multitask') {
    const stations = (props.stations as {glyph: string; label: string; t: number}[]) ?? [];
    const focus = (props.focus as {t: number; i: number}[]) ?? [];
    const swT = F(props.switch_t ?? 1e9);
    const swEnd = F(props.switch_end ?? 1e9);
    const n = stations.length;
    const cardW = W / n - 24 * unit;
    const cardH = Math.min(cardW * 1.25, H * 0.42);
    const rowY = H - cardH;
    const centers = stations.map((_, i) => ({x: (W / n) * (i + 0.5), y: rowY + cardH * 0.42}));
    const chefS = Math.min(W * 0.3, H * 0.3);
    const chef = {x: W / 2, y: chefS * 0.55};

    // active station: scripted focus beats, then fast round-robin while "switching"
    let active = -1;
    let since = 0;
    for (const f of focus) if (frame >= F(f.t)) { active = f.i; since = F(f.t); }
    const period = Math.max(4, Math.round(fps * 0.3));
    if (frame >= swT && frame < swEnd) {
      const k = Math.floor((frame - swT) / period);
      active = k % n;
      since = swT + k * period;
    }
    let prev = active;
    if (frame >= swT && frame < swEnd) prev = (active + n - 1) % n;
    else for (const f of focus) if (F(f.t) <= since - 1) prev = f.i;
    const mv = ramp(frame, since, Math.min(6, period - 1));
    const p0 = prev >= 0 ? centers[prev] : chef;
    const p1 = active >= 0 ? centers[active] : chef;
    const tx = p0.x + (p1.x - p0.x) * mv;
    const ty = p0.y + (p1.y - p0.y) * mv;
    const switching = frame >= swT && frame < swEnd;
    const chefBob = switching ? Math.sin(frame * 1.3) * 6 * unit : 0;

    return (
      <div style={{position: 'absolute', inset: 0}}>
        {/* focus beam: chef -> the one station being worked on */}
        {active >= 0 ? (
          <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
            <line x1={chef.x} y1={chef.y + chefS * 0.45} x2={tx} y2={ty - cardH * 0.42} stroke={A}
              strokeWidth={5 * unit} strokeDasharray={`${14 * unit} ${10 * unit}`} strokeDashoffset={-frame * 3 * unit}
              style={{filter: g ? `drop-shadow(0 0 ${8 * g * unit}px ${A})` : 'none'}} />
            <circle cx={tx} cy={ty - cardH * 0.42} r={9 * unit} fill={A} />
          </svg>
        ) : null}
        {abs({x: chef.x - chefS / 2, y: chef.y - chefS * 0.55 + chefBob, w: chefS, h: chefS},
          <Glyph name="chef" size={chefS} color={theme.fg} g={g} />)}
        {abs({x: 0, y: chef.y + chefS * 0.5 + 6 * unit, w: W, h: 44 * unit},
          <div style={{textAlign: 'center'}}>{chip(switching ? 'switching…' : '1 chef', switching ? A : theme.muted, 24 * unit)}</div>)}
        {stations.map((s, i) => {
          const t = at(s.t, 9);
          const on = i === active;
          const col = on ? A : theme.fg;
          const x = (W / n) * i + 12 * unit;
          return abs({x, y: rowY + (1 - t) * 30 * unit, w: cardW, h: cardH}, (
            <div style={{width: '100%', height: '100%', borderRadius: theme.radius * unit, background: theme.panel,
              border: `${3 * unit}px solid ${on ? A : theme.panelBorder}`, boxShadow: on && g ? `0 0 ${26 * g * unit}px ${A}66` : 'none',
              display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 14 * unit,
              transform: `scale(${on ? 1.04 : 1})`}}>
              <Glyph name={s.glyph} size={cardW * 0.52} color={col} g={on ? g : 0} />
              <div style={{fontFamily: mono, fontSize: 25 * unit, letterSpacing: 2 * unit, color: on ? A : theme.muted,
                textTransform: 'uppercase'}}>{s.label}</div>
            </div>
          ), {opacity: t}, i);
        })}
      </div>
    );
  }

  // ---------------------------------------------------------------- thread: 1 kitchen (process), 3 chefs, shared pantry
  if (mode === 'thread') {
    const stations = (props.stations as {glyph: string; label: string; t: number}[]) ?? [];
    const n = stations.length || 3;
    const pad = 26 * unit;
    const headH = 70 * unit;
    const tProc = at(props.process_t, 10);
    const tThr = F(props.threads_t ?? 1e9);
    const tShared = at(props.shared_t, 12);
    const colW = (W - pad * 2) / n;
    const chefS = Math.min(colW * 0.62, H * 0.2);
    const chefY = headH + pad;
    const stS = chefS * 0.75;
    const stY = chefY + chefS + 16 * unit;
    const thrY = stY + stS + 18 * unit;
    const pantryS = Math.min(H * 0.2, W * 0.24);
    const pantryY = H - pad - pantryS - 40 * unit;
    const border = tProc > 0 ? A : theme.panelBorder;
    return (
      <div style={{position: 'absolute', inset: 0}}>
        <div style={{position: 'absolute', inset: 0, borderRadius: theme.radius * 1.4 * unit, background: theme.panel,
          border: `${4 * unit}px ${tProc > 0.5 ? 'solid' : 'dashed'} ${border}`,
          boxShadow: tProc > 0 && g ? `0 0 ${30 * g * tProc * unit}px ${A}55` : 'none'}} />
        {abs({x: pad, y: pad * 0.8, w: W - pad * 2, h: headH}, (
          <div style={{display: 'flex', alignItems: 'center', gap: 16 * unit}}>
            <span style={{fontFamily: mono, fontSize: 30 * unit, letterSpacing: 4 * unit, color: theme.fg}}>1 KITCHEN</span>
            <span style={{opacity: tProc, transform: `translateX(${(1 - tProc) * 20 * unit}px)`, display: 'inline-block'}}>
              {chip('= 1 process', A, 28 * unit)}
            </span>
          </div>
        ))}
        {/* shared pantry, wired to every chef */}
        {tShared > 0 ? (
          <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', opacity: tShared}}>
            {Array.from({length: n}, (_, i) => {
              const x = pad + colW * (i + 0.5);
              return <path key={i} d={`M ${x} ${thrY + 50 * unit} L ${W / 2} ${pantryY}`} stroke={A} strokeWidth={4 * unit}
                fill="none" strokeDasharray={`${12 * unit} ${10 * unit}`} strokeDashoffset={frame * 2.5 * unit}
                style={{filter: g ? `drop-shadow(0 0 ${6 * g * unit}px ${A})` : 'none'}} />;
            })}
          </svg>
        ) : null}
        {abs({x: W / 2 - pantryS / 2, y: pantryY + (1 - tShared) * 20 * unit, w: pantryS, h: pantryS + 40 * unit}, (
          <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6 * unit}}>
            <Glyph name="pantry" size={pantryS * 0.8} color={A} g={g} />
            {chip('shared resources', A, 22 * unit)}
          </div>
        ), {opacity: tShared})}
        {stations.map((s, i) => {
          const cx = pad + colW * i;
          const tc = ramp(frame, F(props.chefs_t) + i * 3, 8);
          const ts = at(s.t, 9);
          const tt = ramp(frame, tThr + i * 4, 8);
          const busy = ts >= 1 ? Math.sin((frame + i * 7) * 0.5) * 4 * unit : 0;
          return (
            <React.Fragment key={i}>
              {abs({x: cx + (colW - chefS) / 2, y: chefY + (1 - tc) * 24 * unit + busy, w: chefS, h: chefS},
                <Glyph name="chef" size={chefS} color={theme.fg} g={g} />, {opacity: tc})}
              {abs({x: cx, y: stY, w: colW, h: stS}, (
                <div style={{display: 'flex', justifyContent: 'center', transform: `scale(${0.6 + 0.4 * ts})`}}>
                  <Glyph name={s.glyph} size={stS} color={A} g={g} />
                </div>
              ), {opacity: ts})}
              {abs({x: cx, y: thrY, w: colW, h: 44 * unit},
                <div style={{textAlign: 'center', fontFamily: mono, fontSize: 22 * unit, color: theme.muted, letterSpacing: 2 * unit,
                  textTransform: 'uppercase', opacity: ts * (1 - tt)}}>{s.label}</div>)}
              {abs({x: cx, y: thrY - 4 * unit, w: colW, h: 50 * unit},
                <div style={{textAlign: 'center'}}>{chip(`thread ${i + 1}`, theme.fg, 22 * unit, tt)}</div>)}
            </React.Fragment>
          );
        })}
      </div>
    );
  }

  // ---------------------------------------------------------------- process: 3 walled-off kitchens in parallel
  const k = Number(props.count ?? 3);
  const gapY = 22 * unit;
  const kh = (H - gapY * (k - 1)) / k;
  const tName = F(props.name_t ?? 1e9);
  const parF = F(props.parallel_t ?? 1e9);
  const items: [string, unknown, string][] = [['chef', props.chefs_t, 'chef'], ['basket', props.ingredients_t, 'ingredients'],
    ['oven', props.equipment_t, 'equipment']];
  return (
    <div style={{position: 'absolute', inset: 0}}>
      {Array.from({length: k}, (_, j) => {
        const tk = ramp(frame, F(props.kitchens_t) + j * 4, 9);
        const y = j * (kh + gapY);
        const running = frame >= parF;
        const prog = running ? ((frame - parF) / (fps * 2.2)) % 1 : 0;
        const named = frame >= tName;
        const tn = ramp(frame, tName + j * 3, 8);
        const iconS = Math.min(kh * 0.52, W * 0.17);
        return abs({x: (1 - tk) * -40 * unit, y, w: W, h: kh}, (
          <div style={{position: 'relative', width: '100%', height: '100%', borderRadius: theme.radius * 1.3 * unit,
            background: theme.panel, border: `${5 * unit}px solid ${running ? A : theme.panelBorder}`,
            boxShadow: running && g ? `0 0 ${22 * g * unit}px ${A}44` : 'none', overflow: 'hidden'}}>
            <div style={{position: 'absolute', left: 24 * unit, top: 16 * unit, display: 'flex', gap: 12 * unit, alignItems: 'center'}}>
              <span style={{fontFamily: mono, fontSize: 24 * unit, letterSpacing: 3 * unit, color: theme.muted,
                opacity: 1 - tn}}>{`KITCHEN ${j + 1}`}</span>
              {named ? <span style={{position: 'absolute', left: 0, top: -4 * unit, opacity: tn}}>
                {chip(`process ${j + 1}`, A, 22 * unit)}</span> : null}
            </div>
            <div style={{position: 'absolute', left: 0, right: 0, top: kh * 0.22, height: kh * 0.62, display: 'flex',
              justifyContent: 'space-around', alignItems: 'center'}}>
              {items.map(([glyph, t, label], m) => {
                const ti = ramp(frame, F(t) + j * 2, 8);
                const bob = running && m === 0 ? Math.sin((frame + j * 9) * 0.55) * 5 * unit : 0;
                return (
                  <div key={m} style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6 * unit,
                    opacity: ti, transform: `translateY(${(1 - ti) * 16 * unit + bob}px)`}}>
                    <Glyph name={glyph} size={iconS} color={m === 0 ? theme.fg : A} g={g} />
                    <span style={{fontFamily: mono, fontSize: 19 * unit, letterSpacing: 2 * unit, color: theme.muted,
                      textTransform: 'uppercase'}}>{label}</span>
                  </div>
                );
              })}
            </div>
            {/* work progress: all three fill at the same time = parallel */}
            <div style={{position: 'absolute', left: 24 * unit, right: 24 * unit, bottom: 14 * unit, height: 8 * unit,
              borderRadius: 99, background: `${theme.muted}44`, opacity: running ? 1 : 0}}>
              <div style={{width: `${Math.round(prog * 100)}%`, height: '100%', borderRadius: 99, background: A,
                boxShadow: glow(theme, A, 8)}} />
            </div>
          </div>
        ), {opacity: tk}, j);
      })}
      {frame >= parF ? abs({x: 0, y: -62 * unit, w: W, h: 50 * unit},
        <div style={{textAlign: 'right', opacity: ramp(frame, parF, 8)}}>{chip('parallel ▶', A, 24 * unit)}</div>) : null}
      <span style={{display: 'none', fontFamily: disp}} />
    </div>
  );
};

export default Kitchen;
