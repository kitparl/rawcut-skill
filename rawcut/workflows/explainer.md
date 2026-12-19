# Faceless explainer (animated tech reel) — voice first

Use for reels/shorts with no camera: UI mocks, diagrams, dot icons, karaoke captions, all timed to the user's
voice. Engine: Remotion (`setup.sh --remotion`; license free for individuals / orgs ≤ 3 people).
Looks: `mono-dot` (black, dot-matrix icons, blue accent) and `neon-hud` (dark green, neon glow, red problem /
green solution states). Series name, handle and accent live in `03_MISC_ASSETS/brand.yaml`
(copy `templates/brand/brand.yaml`; placeholders until the user decides).

## Frame and motion

Start with the visual that explains the beat. A story can open on a place, a tutorial on a UI action,
and a comparison on two competing outcomes. Use a scene title only when it adds context beyond the captions.
Keep enough contrast for the voice captions and check the transition into the next scene.

- Leave the top clear by default. Theme and accent still apply. Enable only requested branding under
  `explainer.branding`, e.g. `branding: {name: true, handle: true}`. An episode needs both `episode: 3`
  and `branding: {episode: true}`. The segmented Story line requires `progress: true` inside `branding`.
  The same switches under `series.<key>.branding` in brand.yaml set defaults. The plan overrides each field.
  For a handle only at the end, use `end_card.props.handle`.
- Omit `slot` to auto-place simultaneous foreground items in rows on portrait and columns on landscape.
  For a custom composition set all foreground slots explicitly. Named slots keep text clear of captions.
  Weather and unlabelled city backdrops fill the frame with an omitted or `full` slot.
- Scene `transition: auto` selects a short push on a title or change of state, a pull for diagrams and maps,
  a slide for UI, or a cut. Override with `cut`, `push`, `pull` or `slide`. These keep word timing fixed.
  For a hard reveal use a cut and `enter: none` on the element.

## Type packs (fonts + text motion) — pick one per video
Choose `mono-dot`, `neon-hud`, `sunset`, `blueprint` or `orchid` as the theme. **typography and text animation come from the type pack**. Set `type_pack:` in the
plan from the topic and tone (the engine guesses from the script if you don't; `series.type_pack` in brand.yaml
sets a series default):

| `type_pack` | Look | Captions | Use for |
|---|---|---|---|
| `bold-viral` | Montserrat Black, CAPS | 1–3 words pop in, keyword in a yellow box | motivation, money, facts, hooks |
| `clean-creator` (default) | Poppins SemiBold | full line, spoken word on an accent pill | tutorials, tech, how-to |
| `editorial` | Instrument Serif italic titles + Inter | words fade up, keyword in serif italic | storytelling, history, aesthetic |
| `hype` | Anton condensed, CAPS | one word at a time, slam + jitter, keyword red | news, shocking facts, exposés |

Keywords: numbers/₹/% and words from `title_card`s are highlighted automatically (≤ 1 per caption). For the hook,
name 1–3 words yourself: `captions: {style: karaoke, emphasis: ["90%", "galti"]}` (replaces the automatic pick).
Every pack has a Devanagari face (Poppins / Noto Serif Devanagari / Baloo 2); QC X05 checks the pack's fonts.

## Steps
1. **Voice.** The user records the VO (Hinglish is fine). Put it in `01_RAW_CLIPS/<P>/`. No VO yet → a draft may
   use `$R tts` (macOS `say`, synthetic, **disclosed**), then re-time when the real VO arrives.
2. `$R ingest -p P` → `$R analyze -p P --transcribe --language hi` (model ≥ small writes Devanagari; the engine
   converts it to Roman Hinglish with `config/hinglish_glossary.yaml` + `03_MISC_ASSETS/glossary.yaml`).
2b. **Clean the voice:** `$R voice -p P` (several takes: `--take A --take B …`, in order; never join them by hand) → AI denoise when the take is noisy (DeepFilterNet, local; `--denoise
   on|off` to force), pauses > 0.6 s shortened to 0.25 s and pure fillers (umm/uh/hmm/aa) cut automatically —
   never "matlab/like/basically". Lines said twice are **questions for the user**: show both versions, then
   `--approve N` (cut the first) or `--reject N` (keep both). `--restore N` undoes an automatic cut. The original
   is untouched; the clean WAV in `03_MISC_ASSETS/<P>/voice/` has its own remapped transcript — use it for
   `voice:` and `audio.voiceover` and for `words`/`sync-check` below (`--asset <clean path>`).
3. `$R words -p P` — Roman word list with times; `LOW` marks low-confidence words. Fix mishearings with
   `--fix "OLD@SECONDS=NEW"` (stored per project, survives re-transcription). Check names and numbers.
4. `$R sync-check -p P` — measured transcript-vs-audio word timing. p90 ≤ 67 ms (2 frames) → trust word
   anchors; larger → say so, and anchor key beats a few frames late/early by hand (`in: 12.40`).
5. **Script the picture.** Copy `templates/plans/explainer_template.yaml` to `plans/draft.yaml`. One idea per
   scene; a scene starts on a spoken word (`on: "word:atomic"`); every element appears on the word that names it
   (`in: "word:database"`, `"word:cache#2"` for the 2nd time it is said, `"s2.end-0.5"`, seconds). Diagram nodes /
   edges / map pins take `in:`; chat messages / list rows take `at:`. Give each choice a `note:`.
   - Hook in the first scene (a `title_card` problem statement or the bug in one picture).
   - `state: problem` / `solution` scenes color the whole frame; use them for the turn of the story.
   - Data components (`counter`, `bar_chart`, `line_chart`, `social_card`) need `source:` or `illustrative: true`
     (shows an ILLUSTRATIVE label). Never fake real-company numbers or quotes.
   - No third-party logos by default: generic glyphs + the brand's name in text.
   - For real cutaways, follow [automatic stock](edit.md#automatic-stock). Use top-level `overlays` with
     `at: "word:…"`. Keep captions and any requested branding visible. Inspect the composite and
     list numbered choices at review. Keep the scene kit when a cutaway would obscure the explanation.
6. `$R build -p P --plan plans/draft.yaml` → errors name the element and the word (ambiguous words list every
   occurrence with its time).
7. `$R render -p P --preview` → `$R review -p P` → **look at the events sheet** (X01–X06 cover safe area, text size,
   hold time, caption band, glyphs, illustrative labels). Motion and sync can't be judged from stills: say so,
   or scrub with `$R studio-preview -p P` (local Remotion Studio, nothing uploaded).
8. Changes in chat → `$R revise -p P --instruction "..."` → minimal edit of `plans/draft.yaml` → build → render.
9. Final: `$R render -p P` → `$R review -p P` → `$R deliver -p P --version N` (MP4 + Roman SRT/VTT).

Rendering cost (M1 Pro, measured): ~35–70 s of Remotion time per 60 s of 1080×1920 video, plus mix and encode.
The whole picture is one cached segment: any change re-renders the full explainer.

## Scene kit (world visuals)
- `weather {kind: rain|snow|fog|sun|wind, intensity}` — full-box layer, drawn behind other elements.
- `mover {vehicle: car|train|bike|bus|truck|plane|walker, path: [[x,y],…] (0..1 in its box), speed, loop, trail, label}`.
- `crowd {count, arrangement: queue|cluster|grid, highlight, label}` · `place {kind: city|office|shop|home|station|
  school|factory|hospital, label}` (city = animated skyline; others = one landmark).
Pick them from the script: if the voice says "baarish mein…", add rain; "metro station pe…", place station + train.

## 3D scenes
`scene3d` draws real 3D in its box, in the theme's colors. Use one where depth explains something or for the hook.
- `{kind: text, text: "RACE\nCONDITION"}` extruded letters, Latin script only.
- `{kind: phone, title, lines: [up to 4]}` a floating phone. Hindi works here.
- `{kind: layers, items: [{label, sub, in: "word:api"}], highlight: 2}` 2 to 6 stacked slabs that arrive on their words.
- `{kind: globe, arcs: [{from: {lat, lon}, to: {lat, lon}}], focus: {lat, lon}}` a dot globe with routes.
It takes `state`, `in`, `out` and `slot` like any element and needs a machine that can run WebGL. Custom components may
import `@remotion/three`. Load fonts and models from local files only.

## Sound design
Every build adds sounds timed to the picture — no extra plan lines:
- **UI**: title_card → boom, cards (code/chat/form/list/social/browser/phone/map/charts) → whoosh,
  notification → ding, terminal (`enter: type`) → typing, diagram edges → zip, counter → tick, end_card / icon /
  crowd → pop. Same sound landing within 6 frames plays once.
- **Ambience** for exactly the visible span: rain, wind (snow = soft wind), train, engine (car/bus/truck/bike),
  jet (plane), traffic (city/station).
- **Mood bed** per scene: `bed_problem` (tense) / `bed_solution` (bright) / `bed_neutral`, very quiet, ducked.
- Levels vs the voice: UI −18 dB, ambience −24, bed −19 (then ducked; about 22 LU under); the voice stays on top (tested ≤ 1.5 LU change).
- Chat control: "sounds band karo" → `sound: {ui: false, ambience: false, bed: false}`; "music mat daalo" →
  `bed: false`; "thoda kam" → `level: -2`; one element → `sfx: off` or `sfx: <name>` (`rawcut sound list`).
- The default synth needs no third-party assets. Select `sound: {library: licensed}` for the [bundled recordings](studio.md#footage-and-audio). A specific real sound (train horn, temple bell):
  use licensed local audio for commercial work. For explicit personal use, `rawcut sound fetch "train horn"`
  uses the non-commercial Freesound API (`FREESOUND_API_KEY`, CC0 sounds only). T16 blocks these downloads
  for commercial projects. Ask the user to audition the mix.

## Custom components (when the kit has no fit)
Write `remotion/src/custom/<Project>/<Name>.tsx` with a **default export** following the element contract
(`components/contract.ts`): draw only inside `box`, animate only from `frame`/`tIn`/`tOut`, use `seeded()` for
randomness, use `theme` colors and `stack(theme, …)` fonts. Use it as `type: custom, props: {component: <Name>, …}`.
Before building with it: render stills (`render_still(..., composition="Gallery")`) at entering / mid / at-rest
frames in the chosen theme, **look at them**, and fix until it matches the reel's style; then build → review (QC).
