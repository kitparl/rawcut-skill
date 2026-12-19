# Third-party assets bundled with rawcut

| Asset | Where | License | Source |
|---|---|---|---|
| Fonts (Inter, Space Grotesk, JetBrains Mono, Mukta, Noto Sans/Serif Devanagari, Anton, Instrument Serif, Playfair Display, Montserrat, Poppins, Baloo 2) | `assets/fonts/*` | SIL Open Font License 1.1 (each folder has its OFL.txt) | Google Fonts / JetBrains |
| Icons (Lucide and Feather-derived glyphs) | `remotion/src/icons/icons.json` (generated) | [ISC / MIT notices](https://lucide.dev/license) (Lucide Icons and Contributors, Cole Bemis) | `lucide-static` 1.93.0 via `remotion/scripts/build-assets.mjs` |
| World land dot grid | `remotion/src/data/worldDots.json` (generated) | Public domain | Natural Earth 110m land (`ne_110m_land.geojson`) |
| DeepFilterNet `deep-filter` 0.5.6 (binary + embedded model) | `vendor/deep-filter` (downloaded by `setup.sh --denoise`, not committed) | MIT OR Apache-2.0 (code and model weights) | github.com/Rikorose/DeepFilterNet |


## Audio

- [Carefree](https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037) by Kevin MacLeod (incompetech.com). Original MP3 under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the attribution and disclose edits when publishing.
- [Spooky Dungeon](https://opengameart.org/content/spooky-dungeon) by Memoraphile / You're Perfect Studio and [Epic Boss Battle](https://opengameart.org/content/boss-battle-music) by Juhani Junkala. CC0.
- Seven Kenney effects from [RPG Audio](https://kenney.nl/assets/rpg-audio) and [Music Jingles](https://kenney.nl/assets/music-jingles). CC0.

The nine OGGs are from the [dungeon-haskell collection](https://github.com/jarlah/dungeon-haskell/blob/master/assets/CREDITS.md) with [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) credits. The collection transcodes the orchestral loop to OGG.
