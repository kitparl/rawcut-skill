import {cancelRender, continueRender, delayRender, staticFile} from 'remotion';

// Local fonts only (copied from rawcut/assets/fonts by setup.sh). Never loaded from the network.
const FACES: [string, string, string][] = [
  ['Inter', 'Inter/Inter[opsz,wght].ttf', '100 900'],
  ['Space Grotesk', 'SpaceGrotesk/SpaceGrotesk[wght].ttf', '300 700'],
  ['JetBrains Mono', 'JetBrainsMono/JetBrainsMono[wght].ttf', '100 800'],
  ['Mukta', 'Mukta/Mukta-Regular.ttf', '400'],
  ['Mukta', 'Mukta/Mukta-Medium.ttf', '500'],
  ['Mukta', 'Mukta/Mukta-SemiBold.ttf', '600'],
  ['Mukta', 'Mukta/Mukta-Bold.ttf', '700'],
  ['Mukta', 'Mukta/Mukta-ExtraBold.ttf', '800'],
  // type packs (typepacks.ts)
  ['Montserrat', 'Montserrat/Montserrat[wght].ttf', '100 900'],
  ['Poppins', 'Poppins/Poppins-SemiBold.ttf', '600'],
  ['Poppins', 'Poppins/Poppins-Bold.ttf', '700'],
  ['Poppins', 'Poppins/Poppins-Black.ttf', '900'],
  ['Baloo 2', 'Baloo2/Baloo2[wght].ttf', '400 800'],
  ['Anton', 'Anton/Anton-Regular.ttf', '400'],
  ['Instrument Serif', 'InstrumentSerif/InstrumentSerif-Regular.ttf', '400'],
  ['Noto Serif Devanagari', 'NotoSerifDevanagari/NotoSerifDevanagari[wdth,wght].ttf', '100 900'],
];
// italic faces: [family, file, weight]
const ITALIC: [string, string, string][] = [
  ['Instrument Serif', 'InstrumentSerif/InstrumentSerif-Italic.ttf', '400'],
];

const url = (rel: string) => staticFile(`fonts/${rel}`); // staticFile() URL-encodes special characters itself

let loaded = false;
let ready: Promise<unknown> = Promise.resolve();
/** Resolves when the bundled faces can be used on a canvas (3D labels are painted, not laid out by CSS). */
export const fontsReady = () => ready;
export const loadFonts = () => {
  if (loaded || typeof document === 'undefined') return;
  loaded = true;
  const handle = delayRender('fonts');
  ready = Promise.all(
    [...FACES.map((f) => [...f, 'normal']), ...ITALIC.map((f) => [...f, 'italic'])].map(([family, rel, weight, style]) => {
      const f = new FontFace(family, `url(${url(rel)})`, {weight, style});
      return f.load().then((ff) => (document.fonts as unknown as Set<FontFace>).add(ff));
    }),
  );
  ready
    .then(() => continueRender(handle))
    .catch((e) => cancelRender(e)); // a missing font must fail the render, never fall back silently
};
