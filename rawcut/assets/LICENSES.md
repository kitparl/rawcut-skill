# Third-party assets bundled with rawcut

| Asset | Where | License | Source |
|---|---|---|---|
| Fonts (Inter, Space Grotesk, JetBrains Mono, Mukta, Noto Sans/Serif Devanagari, Anton, Instrument Serif, Playfair Display, Montserrat, Poppins, Baloo 2) | `assets/fonts/*` | SIL Open Font License 1.1 (each folder has its OFL.txt) | Google Fonts / JetBrains |
| Icons (Lucide and Feather-derived glyphs) | `remotion/src/icons/icons.json` (generated) | [ISC / MIT notices](https://lucide.dev/license) (Lucide Icons and Contributors, Cole Bemis) | `lucide-static` 1.93.0 via `remotion/scripts/build-assets.mjs` |
| World land dot grid | `remotion/src/data/worldDots.json` (generated) | Public domain | Natural Earth 110m land (`ne_110m_land.geojson`) |
| DeepFilterNet `deep-filter` 0.5.6 (binary + embedded model) | `vendor/deep-filter` (downloaded by `setup.sh --denoise`, not committed) | MIT OR Apache-2.0 (code and model weights) | github.com/Rikorose/DeepFilterNet |
