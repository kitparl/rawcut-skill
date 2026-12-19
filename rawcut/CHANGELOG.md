# Changelog

## Unreleased
- `scene3d` explainer element: extruded text, phone, layer stack and globe (three.js, local fonts, WebGL only when used).
- `multicam`: sync 2 to 8 cameras by sound with drift correction, then a draft plan that follows the speaker or cuts in pauses.
- `tts` uses local Kokoro voices (Hindi, English) when installed. `dub` turns translated subtitles into an aligned track.
- `image`: free offline text-to-image on Apple Silicon. `upscale`: Real-ESRGAN 2x/4x for stills and short clips.
- `capture`: product-demo recordings of web pages with cursor, clicks, typing, scrolling and zoom.
- `setup.sh --voice | --upscale | --images` install pinned models. Heavy dependencies live in their own environments.
- Audio: stereo phone recordings are folded to mono without cancelling the two mics (was 7-10 dB lost at 500 Hz-2 kHz).
- `rawcut voice --take A --take B`: join takes with matched loudness and a merged transcript.
- Loudness is one constant gain plus a true-peak limiter; loudnorm's dynamic mode no longer rides the mix.
- The voice is brought to -18 LUFS before mixing, so music/SFX gains are relative to it. Default ducking is
  gentler (0.05, 3:1). Explainer levels: UI -18, ambience -24, bed -19 dB.
- Footage sound under a voiceover has its own bus: no dialogue cleanup, and it no longer ducks the music.
- Pause cuts follow the audio, not only ASR word times, so word endings are not chopped.
- QC T17 checks music, footage and SFX against the voice.
- Explainers start with a clear frame. Series name, handle, episode and segmented progress are independently
  optional in `branding`. New builds reclaim unused header space.
- Simultaneous elements without slots arrange in rows or columns. Weather and unlabelled city backdrops can
  fill the frame. Titles, background motion and scene transitions adapt to content while keeping word anchors.

## 0.6.0 — 2026-12-17 — Pixabay stock and per-version licensing
- `stock search` produces numbered Pixabay sheets. `stock fetch` saves a local rendition, provenance and inventory
  entry. Optional `PIXABAY_API_KEY`, 24-hour response cache, rate-limit backoff and SafeSearch.
- Time overlays with `word:phrase#2` or clip anchors. Review packets list numbered stock choices for revisions.
- `deliver` groups the master, `License_Report.json`, `Credits.txt` and `Asset_Sources.csv` under `Final/vNNN/`.
  The report includes media, motion fonts and explainer resources. Local assets can use a nearby `LICENSES.md`.
- T16 defaults to commercial rights, warns on unknowns and fails non-commercial licenses and Freesound API
  downloads. Explicit `rights: personal` keeps the report and skips commercial enforcement.

## 0.5.0 — 2026-12-17 — type packs (trendy fonts + animated captions)
- Explainer `type_pack`: `bold-viral` (Montserrat, pop captions, yellow keyword box), `clean-creator` (Poppins,
  pill captions; default), `editorial` (Instrument Serif + Inter, fade-up), `hype` (Anton, one-word slam).
  Chosen from the plan, then `series.type_pack`, then guessed from the script's words.
- Title cards enter per pack (slam-stagger, slide-blur, fade-track, slam-flash).
- Caption keyword highlight: auto (numbers/₹/%, title words) or `captions.emphasis`.
- New bundled OFL fonts: Montserrat, Poppins, Baloo 2. QC X05 checks the active pack's fonts.

## 0.4.0 — 2026-12-17 — scene kit + automatic sound design
- Scene kit: `weather`, `mover`, `crowd`, `place` components (both themes; seeded particles; world layers behind).
- Automatic, license-free sound: UI sounds on entrances, ambience for world elements' visible spans, per-scene
  mood bed; all synthesized by rawcut (`rawcut.sound.synth`, deterministic, cached in SFX/_generated).
  Voice stays dominant (tested). Overrides: `sound: {ui, ambience, bed, level}`, per-element `sfx`.
- Custom components: `remotion/src/custom/<Project>/<Name>.tsx` → `type: custom` (auto-registered).
- `rawcut sound list|fetch` — fetch is Freesound CC0-only with provenance; key from env only.

## 0.3.0 — 2026-12-17 — voice cleanup (AI denoise + auto-cut)
- `rawcut voice`: derived "clean voice" WAV + remapped transcript and caption corrections; original untouched.
- Auto: pauses > 0.6 s → 0.25 s, pure fillers (umm/uh/hmm/aa, Devanagari forms); never matlab/like/basically.
- Repeated lines (≥ 3 words said again within 8 s) are listed as questions; cut only with `--approve N`.
  Decisions persist; `--restore N` undoes automatic cuts. 15 ms crossfades at every cut (click-free).
- AI denoise: DeepFilterNet binary (`setup.sh --denoise`), applied automatically only on noisy takes
  (noise floor > −50 dBFS or SNR < 25 dB); `--denoise on|off` forces.
- Fix: `norm()` kept Devanagari vowel signs/virama (they were stripped as punctuation).

## 0.2.0 — 2026-12-17 — faceless explainer engine (Remotion)
- `explainer:` plan section → one Remotion-rendered V1 clip; audio, loudness, QC, review, revise, delivery unchanged.
- Roman Hinglish word list from Devanagari ASR (ITRANS + casual rules + glossary); per-project corrections keyed by
  (word, time) so they survive re-transcription (`rawcut words --fix`).
- Word anchors (`word:x`, `word:x#2`, phrases, `id.end-0.5`, seconds) resolved to frames; ambiguous/missing words
  are errors that list occurrences or the closest spoken words. Nested anchors for diagram nodes/edges, map pins,
  chat messages, list rows.
- Themes `mono-dot` and `neon-hud`; series frame with segmented progress, scene titles, problem/solution states,
  karaoke captions. 18 components: title_card, text, code_card, phone, browser, chat, notification, form, list,
  social_card, terminal, icon (dot-matrix Lucide glyphs), diagram (draw-on edges, packets), map (Natural Earth dot
  grid), counter, bar_chart, line_chart, end_card. Data components need `source:` or `illustrative: true`.
- QC X01–X06 (safe area, primary text size, hold time, caption band, glyph coverage, illustrative labels).
- `rawcut sync-check` (transcript vs audio onsets), `rawcut studio-preview` (local Remotion Studio scrubbing).
- Local fonts only (JetBrains Mono added, OFL); assets/LICENSES.md records fonts, icons (ISC) and map (public domain).

## 0.1.0 — 2026-12-10 — first working studio
Engine
- Workspace (four folders + `.studio`), path safety (traversal/symlink escape), Unicode project resolution.
- Ingest: content hashes (cached), stable asset ids, probe (rotation, VFR, HDR, color), broken-file handling, change detection.
- Analysis: scene cuts, black/freeze/silence, EBU R128, frame metrics, faces, heuristic shot scoring, contact
  sheets, waveforms, beat tracking with pulse confidence, local ASR (isolated worker; Hindi auto-upgrade).
- Plan → canonical frame-exact timeline: transitions, clip anchors (`@id.end-0.5`), beat sync, J/L cuts,
  overlays/PiP, auto-reframe paths, captions mapped through the edit, versioning + diffs.
- Renderer: cached per-clip segments, xfade joins, alpha PiP, Python motion engine piped as RGBA (4:4:4 BT.709
  composite), audio buses with sidechain ducking and two-pass loudness, atomic validated outputs.
- Motion graphics: 16 components, 6 type systems, HarfBuzz shaping, per-cluster font fallback, masked reveals,
  springs, counters, charts, captions with collision avoidance.
- QC: 23 measured checks + review packets; rubric recording with evidence; delivery with SRT/VTT, OTIO
  (roundtrip-verified), EDL, ProRes 4444 graphics layer, manifest.
- Learning: scoped knowledge records, candidate→approved lifecycle, counterexamples, rollback, reversible reset,
  outcome attribution, stats from recorded events.

Fixes found by the system's own QC during the build (kept as regression tests)
- Music cut out when dialogue ended (sidechain stops at shortest input) → all buses padded.
- Non-deterministic amix truncation at the first clip's EOF (ffmpeg 9.1 threading) → pad every clip, single-threaded audio graph.
- +6.6 dBTP overshoot from native AAC encoder on a transient → prefer AudioToolbox `aac_at`.
- Missing `color_trc` tag → frame-level `setparams`.
- Hindi ASR in Urdu script with base model → auto-upgrade to `small`.
- Lower third inside Reels UI zone; centered text offset by asymmetric safe area; bar-chart values over tracks;
  captions breaking mid-sentence; captions under lower thirds; tempo reported for non-rhythmic audio.
