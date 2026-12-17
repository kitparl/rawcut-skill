// Type packs: font pairing + caption/title animation style. Mirrors scripts/rawcut/explainer/typepacks.py.
export type TypePack = {
  name: 'bold-viral' | 'clean-creator' | 'editorial' | 'hype';
  fonts: {display: string; body: string; caption: string; devanagari: string; serif?: string};
  displayWeight: number;
  bodyWeight: number;
  uppercase: boolean;
  caption: 'pop' | 'pill' | 'fadeup' | 'slam';
  keyword: 'box' | 'color' | 'serif' | 'fill';
  title: 'slam-stagger' | 'slide-blur' | 'fade-track' | 'slam-flash';
  tracking: number; // letter-spacing in em for body/caption text
  sizeMul: number; // condensed faces need a bigger size to read the same
  charW: number; // average glyph advance / font size of the display face (for auto-fit)
};

const PACKS: Record<TypePack['name'], TypePack> = {
  'bold-viral': {name: 'bold-viral', fonts: {display: 'Montserrat', body: 'Montserrat', caption: 'Montserrat', devanagari: 'Poppins'},
    displayWeight: 900, bodyWeight: 800, uppercase: true, caption: 'pop', keyword: 'box', title: 'slam-stagger',
    tracking: -0.01, sizeMul: 1, charW: 0.74},
  'clean-creator': {name: 'clean-creator', fonts: {display: 'Poppins', body: 'Poppins', caption: 'Poppins', devanagari: 'Poppins'},
    displayWeight: 600, bodyWeight: 600, uppercase: false, caption: 'pill', keyword: 'color', title: 'slide-blur',
    tracking: -0.01, sizeMul: 1, charW: 0.64},
  editorial: {name: 'editorial', fonts: {display: 'Instrument Serif', body: 'Inter', caption: 'Inter', devanagari: 'Noto Serif Devanagari',
    serif: 'Instrument Serif'}, displayWeight: 400, bodyWeight: 500, uppercase: false, caption: 'fadeup', keyword: 'serif',
    title: 'fade-track', tracking: -0.03, sizeMul: 1, charW: 0.5},
  hype: {name: 'hype', fonts: {display: 'Anton', body: 'Inter', caption: 'Anton', devanagari: 'Baloo 2'}, displayWeight: 400, bodyWeight: 600,
    uppercase: true, caption: 'slam', keyword: 'fill', title: 'slam-flash', tracking: 0.01, sizeMul: 1.15, charW: 0.48},
};

export const DEFAULT_PACK: TypePack['name'] = 'clean-creator';

export const getPack = (name?: string | null): TypePack =>
  PACKS[(name ?? DEFAULT_PACK) as TypePack['name']] ?? PACKS[DEFAULT_PACK];
