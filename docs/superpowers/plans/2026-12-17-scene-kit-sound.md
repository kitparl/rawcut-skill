# Scene Kit + Automatic Sound Design Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add composable world visuals (weather, mover, crowd, place) and per-video custom components to the
explainer, plus automatic, license-free sound design: UI sounds, ambience and a mood bed, synthesized locally and
timed to the picture. Optional CC0 sounds come from Freesound.

**Architecture:**
- `rawcut.sound.synth` renders named sounds deterministically (numpy) into cached WAVs in
  `03_MISC_ASSETS/_sfx/generated/`.
- `rawcut.explainer.sound.sound_cues(props, cfg)` turns compiled explainer props into timed cues.
- The Compiler materializes the cues as ordinary `audio.sfx` and `audio.music` items, so the existing mixer,
  ducking, loudness and QC apply.
- New Remotion components join the registry. Custom components are auto-registered from
  `remotion/src/custom/<Project>/`.

**Tech Stack:** Python 3.12 + numpy + ffmpeg; Remotion 4.0.550 / React; Lucide (ISC).

**Spec:** `docs/superpowers/specs/2026-12-17-scene-kit-sound-design.md`

## Global Constraints
- Levels relative to the voice: UI −22 dB, ambience −28 dB, bed −30 dB. The final mix is −14 LUFS ±1.
- Voice dominance: voice-only vs full-mix integrated loudness differs by ≤ 1.5 LU.
- UI sounds on entrances only. Ambience spans equal the element's visibility (±1 frame). Cue frames equal
  entrance frames (±1).
- Synthesized sounds are deterministic (seeded) and keyed by (name, params, seed, `SYNTH_VERSION`).
- Freesound: CC0 only, key from `FREESOUND_API_KEY` env only (never written or logged), provenance JSON next to
  each file.
- Custom components: `remotion/src/custom/<Project>/<Name>.tsx`, element type `custom` with
  `props.component`. Same element contract (box-bounded, frame-driven, seeded randomness).

## Review Focus
1. **Many elements entering on the same frame.** This must not stack 5 whooshes into one loud blast: same-type
   UI cues within 6 frames merge into one. Test: Task 2, `test_simultaneous_cues_collapse`.
2. **An element visible across the whole video** (e.g. full-length rain). The ambience must loop seamlessly for
   any length, with no gap or click at loop points. Test: Task 1, `test_ambience_loops_without_gaps`.
3. **User turns sound off globally or per element in chat.** No cue must remain. Test: Task 2,
   `test_overrides_disable_cues`.
4. **A custom component that throws or is missing.** Expect a compile error naming the file, never a silent
   placeholder in the final. Test: Task 5, `test_custom_component_missing_rejected`.
5. **Freesound returns a mix of licenses.** Only CC0 is downloaded; missing key = clear message. Test: Task 6,
   `test_fetch_cc0_only`.

---

### Task 1: Synth sound library
**Files:** create `scripts/rawcut/sound/__init__.py`, `scripts/rawcut/sound/synth.py`; test
`tests/test_sound.py`.

**Interfaces — produces:**
- `NAMES`, which contains:
  - UI: `boom, whoosh, ding, typing, zip, tick, pop`
  - ambience: `rain, wind, train, engine, jet, traffic`
  - bed: `bed_neutral, bed_problem, bed_solution`
- `synth(name: str, duration: float, seed: int = 0, sr: int = 48000) -> np.ndarray` (float32 mono, peak ≤ 0.9).
- `ensure_sound(ws, name: str, duration: float, seed: int = 0) -> Path`: writes
  `03_MISC_ASSETS/_sfx/generated/<name>_<dur ms>_<key8>.wav` if missing.
- Ambience and bed sounds are built loop-seamless: render 1 s longer and crossfade the tail into the head.

- [ ] Tests:
  - `test_synth_is_deterministic`: same bytes twice.
  - `test_durations_and_peaks`: for every name, length = round(duration × sr) and peak ≤ 0.9.
  - `test_ui_sounds_have_transient_and_tail`: energy in the first 50 ms is above the last 50 ms.
  - `test_rain_is_broadband_and_ding_is_tonal`: spectral flatness rain > 0.3, ding < 0.1.
  - `test_ambience_loops_without_gaps`: no 20 ms window below −50 dBFS for rain/train/traffic at 30 s.
  - `test_ensure_sound_caches`: the second call doesn't rewrite (mtime unchanged).
- [ ] RED → implement → GREEN; run the full suite.

### Task 2: Sound cues from explainer props
**Files:** create `scripts/rawcut/explainer/sound.py`; modify `schemas/explainer.schema.json`:
- `sound: {ui, ambience, bed: bool, level: number −3..3}` on the explainer
- `sfx: "off" | <name>` on elements

Test in `tests/test_explainer_unit.py`.

**Interfaces — produces:** `sound_cues(props: dict, section_sound: dict) -> list[{"name", "inF", "outF", "kind":
"ui"|"ambience"|"bed", "gain_db", "id"}]`. The mapping:
- title_card → boom
- code_card / chat / form / list / social_card / browser / phone → whoosh
- notification → ding
- terminal → typing over its typing span (first 70% of visible)
- diagram → zip at each edge appearance
- counter → tick over 1.2 s
- end_card → pop
- weather → by kind: rain → rain, wind → wind, snow → wind at −6 dB, fog → none, sun → none
- mover → by vehicle: train → train, car/bus/truck/bike → engine, plane → jet, walker → none
- place city → traffic
- one bed cue per scene by state, with 0.5 s fades

Same-name UI cues within 6 frames merge. Gains: UI −22, ambience −28, bed −30, plus `level`.

- [ ] Tests:
  - `test_ui_cue_on_entrance_frame`
  - `test_ambience_spans_visibility`
  - `test_bed_follows_scene_state`
  - `test_simultaneous_cues_collapse`
  - `test_overrides_disable_cues`
- [ ] RED → implement → GREEN.

### Task 3: Materialize cues in the timeline + mix check
**Files:** modify `scripts/rawcut/plan.py` (`_compile_explainer` returns sfx/music audio clips built from
`sound_cues` via `ensure_sound`; re-ingest so the files are assets); test in `tests/test_explainer_unit.py` and
`tests/test_explainer_render.py`.
- Generated sounds are placed with `at = inF/fps`, `duration = (outF-inF)/fps`, `gain_db`, `duck: false` for
  UI cues and `duck: true` for the bed.
- Ambience is ducked lightly by the existing music ducking (role `music` for the bed, `sfx` for the rest).

- [ ] Tests:
  - `test_timeline_has_sound_tracks_on_frames` (unit)
  - `test_voice_stays_dominant` (render: the full mix vs a `sound: {ui: false, ambience: false, bed: false}`
    render differ ≤ 1.5 LU, final −14 ±1)
- [ ] RED → implement → GREEN.

### Task 4: Scene kit components
**Files:**
- Create `remotion/src/components/{Weather,Mover,Crowd,Place}.tsx`.
- Regenerate icons: add Lucide `train-front, car, bike, bus, truck, plane, footprints, building, building-2,
  store, house, school, factory, hospital`.
- Update the schema, `registry_types.json`, `register.ts`, QC `FONT_TOKENS`, and template examples.

Props:
- `weather {kind: rain|snow|fog|sun|wind, intensity: 0..1 (0.6)}`: particles are seeded by element id. It may
  use `slot: full`. It renders behind other elements (lower z).
- `mover {vehicle: car|train|bike|bus|truck|plane|walker, path: [[x,y],...] in 0..1 box coords (≥2 points),
  speed: 0.2..3 (1 = path in 3 s), loop: bool, trail: bool, label?}`
- `crowd {count: 1..40, arrangement: queue|cluster|grid, highlight?: index, label?}`
- `place {kind: city|office|shop|home|station|school|factory|hospital, label?}`

- [ ] Tests: the gallery renders each new type (`GALLERY_TYPES` extended); unit schema/template coverage
  (`ALL_TYPES` extended).
- [ ] Visual check of both themes at multiple frames (moving states), then fix.

### Task 5: Custom component backup
**Files:**
- Modify `scripts/rawcut/explainer/remotion.py`:
  `write_custom_index() -> list[str]` generates `remotion/src/custom/index.ts`, which imports every
  `custom/*/*.tsx` and calls `register('custom:<Project>/<Name>', C)`.
- Modify `compile.py`: type `custom` requires `props.component`, and the file
  `remotion/src/custom/<Project>/<component>.tsx` must exist. Otherwise a compile error names the path.
- Element.tsx maps type `custom` to `custom:<project>/<component>`; `project` is passed in props.
- Docs section on writing one.

- [ ] Tests:
  - `test_custom_component_missing_rejected`
  - `test_custom_component_renders` (writes `custom/_Test/Box.tsx`, renders a still, then cleans up)
- [ ] RED → implement → GREEN.

### Task 6: Freesound CC0 fetch (optional)
**Files:** create `scripts/rawcut/sound/freesound.py`; CLI `sound fetch "<query>" [--max-duration 20]`.
- `search(query, key, max_duration) -> list[dict]` uses
  `GET https://freesound.org/apiv2/search/text/?query=..&filter=license:"Creative Commons 0" duration:[0 TO
  max]&fields=id,name,username,license,previews,duration,url&token=KEY`.
- It also re-checks that `license` contains `publicdomain/zero` (defence in depth).
- `fetch(ws, query) -> Path` downloads `previews["preview-hq-mp3"]` to `03_MISC_ASSETS/_sfx/cc0/<id>_<slug>.mp3`
  plus `.provenance.json` (id, name, author, url, license, query, fetched_at).
- No key → `StudioError(E_PERMISSION, …, hint="set FREESOUND_API_KEY (free account at freesound.org)")`.

- [ ] Tests: `test_fetch_cc0_only` (stub `urlopen` with mixed licenses), `test_fetch_needs_key`,
  `test_key_never_written` (the provenance has no token).
- [ ] RED → implement → GREEN.

### Task 7: Docs + status
- `workflows/explainer.md`: a sound section, the kit vocabulary, custom components and the chat overrides.
- `SKILL.md` routing; BUILD_STATUS; CHANGELOG 0.4.0. Run the full suite.
