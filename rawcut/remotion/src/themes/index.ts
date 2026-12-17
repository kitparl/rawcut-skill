import {getPack, type TypePack} from '../typepacks';

export type Theme = {
  name: 'mono-dot' | 'neon-hud';
  bg: string;
  fg: string;
  muted: string;
  accent: string;
  problem: string;
  solution: string;
  panel: string;
  panelBorder: string;
  glow: number; // 0..1 neon glow strength
  radius: number; // px at 1080 width
  fonts: {display: string; body: string; caption: string; mono: string; devanagari: string};
  pack: TypePack;
  displayWeight: number;
  dotIcons: boolean;
};

const DEVA = 'Mukta';

export const monoDot: Theme = {
  name: 'mono-dot',
  bg: '#000000',
  fg: '#F2F2F2',
  muted: '#6E6E73',
  accent: '#3B82F6',
  problem: '#FF4D5E',
  solution: '#34D399',
  panel: '#0C0C0E',
  panelBorder: 'rgba(255,255,255,0.10)',
  glow: 0,
  radius: 20,
  fonts: {display: 'Inter', body: 'Inter', caption: 'Inter', mono: 'JetBrains Mono', devanagari: DEVA},
  pack: getPack(),
  displayWeight: 600,
  dotIcons: true,
};

export const neonHud: Theme = {
  name: 'neon-hud',
  bg: '#06120C',
  fg: '#E8FFF1',
  muted: '#5F8370',
  accent: '#39FF88',
  problem: '#FF3B4E',
  solution: '#39FF88',
  panel: 'rgba(9,30,19,0.78)',
  panelBorder: 'rgba(57,255,136,0.32)',
  glow: 0.6,
  radius: 16,
  fonts: {display: 'Space Grotesk', body: 'Inter', caption: 'Inter', mono: 'JetBrains Mono', devanagari: DEVA},
  pack: getPack(),
  displayWeight: 700,
  dotIcons: true,
};

/** Colour theme + type pack: the pack supplies display/body/caption/Devanagari faces, the theme keeps its mono face. */
export const getTheme = (name: string, accent?: string | null, packName?: string | null): Theme => {
  const base = name === 'mono-dot' ? monoDot : neonHud;
  const t = accent ? {...base, accent, solution: base.name === 'neon-hud' ? accent : base.solution} : base;
  const pack = getPack(packName);
  return {...t, pack, displayWeight: pack.displayWeight,
    fonts: {display: pack.fonts.display, body: pack.fonts.body, caption: pack.fonts.caption, mono: t.fonts.mono,
      devanagari: pack.fonts.devanagari}};
};

/** CSS font stack: theme/pack font first, the pack's Devanagari face, Mukta, then a generic family. */
export const stack = (t: Theme, kind: keyof Theme['fonts']): string =>
  `'${t.fonts[kind]}', '${t.fonts.devanagari}', '${DEVA}', ${kind === 'mono' ? 'monospace' : 'sans-serif'}`;

export const stateColor = (t: Theme, s: string): string =>
  s === 'problem' ? t.problem : s === 'solution' ? t.solution : t.accent;

/** Neon glow as a text-shadow / box-shadow value (empty for flat themes). */
export const glow = (t: Theme, color: string, px = 18): string =>
  t.glow > 0 ? `0 0 ${px * t.glow}px ${color}, 0 0 ${px * 2.2 * t.glow}px ${color}55` : 'none';
