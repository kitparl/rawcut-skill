# Changelog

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
