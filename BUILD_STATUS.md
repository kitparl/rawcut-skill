# BUILD_STATUS — rawcut 0.6.0 + studio updates (2026-12-19)

Environment: macOS 27.0.1 arm64 (M1 Pro, 16 GB), ffmpeg 9.1 (Homebrew ffmpeg-full, keg-only), Python 3.12.16
venv (uv), Pillow 13 + raqm 0.11/HarfBuzz 14.5 (via Homebrew fribidi), OpenCV 4.14, faster-whisper 1.2.1,
OpenTimelineIO 0.18.1. Skill installed: `~/.claude/skills/rawcut → rawcut/` (symlink).

[Studio guide](rawcut/workflows/studio.md) · [License sources](rawcut/assets/LICENSES.md)

## Rawcut Studio dashboard · 2026-12-19

[Launch and workflow](rawcut/workflows/dashboard.md) · `preview` · `rawcut/bin/rawcut dashboard`

The loopback Python server serves bundled React, consumes the engine's inventories and version registry,
streams imports and range responses, and caches FFmpeg derivatives. The dashboard tracks external CLI work,
refreshes folder metadata, folds append-only comment events and writes revision briefs for context.
The original one-render review command is still supported.

The pre-existing suite passed 295 tests in 538.45 s. A separate focused run passed 42 tests including
the initial five Studio tests. An expanded standalone run passed all eight Studio integration tests, including shared audio, reference analysis and analytics. The Playwright workflow passed with Remotion's bundled Chromium on a
disposable workspace. The legacy JavaScript review test passed. The existing workspace showed six projects,
37 render files and two comments. Desktop and phone-sized views were inspected. No project content was
changed in that workspace. Automated browser launch tests use a stub for the default browser.
Actual remote stock, analytics calls and multi-gigabyte transfers were not exercised in this verification.
See the [operating boundaries](rawcut/workflows/dashboard.md#operations-and-boundaries) for polling,
frame accuracy, supported imports and cancellation.

On 2026-12-19, `bin/rawcut-test -ra` passed all 295 tests in 497.97 seconds. A separate run of 129 focused tests also passed. After the final permission-refresh and timestamp fixes, four targeted Python tests, `node tests/review_client.mjs`, Remotion's `npm run typecheck` and `git diff --check` passed. The local doctor reported `ready=True`.

Adapters exercised by tests are recorded in `rawcut/tests/last_run.json` and shown by `doctor`.

## Status matrix
| Capability | State | Evidence |
|---|---|---|
| Workspace scaffold, project resolution, path safety | ✅ tested | traversal/symlink/Unicode/ambiguity tests |
| Ingest: hashing, probe, rotation, VFR, HDR flags, broken files, change detection | ✅ tested | integration: broken file → `decode_error`, rotated phone clip 1080×1920 |
| Analysis: scenes, black, freeze, silence, R128, sharpness/exposure/motion, faces, contact sheets | ✅ tested | cuts at 2.0/3.0 s and black 2–3 s detected on fixture |
| Beat tracking + pulse confidence | ✅ tested | synthetic 120 BPM → 119.5 (0.4%); tones/speech rejected |
| ASR (faster-whisper, isolated worker), Hindi auto-upgrade to `small` | ✅ tested | English exact; Hindi Devanagari after upgrade (base wrote Urdu script) |
| Reference style profile (measured) + qualitative recording | ✅ run | 0.8 s median shots / 62.5 cuts/min on fixture; unknowns explicit |
| Plan → frame-exact timeline (transitions, anchors, beat sync, J/L, overlays, captions through edit) | ✅ tested | schema-validated timelines; anchor + overlap assertions |
| Auto-reframe (faces → saliency, operator smoothing) | ✅ tested | keyframed crop paths in integration build |
| Render: cached segments, xfade, PiP alpha, punch-in/pan, blur-fill, speed, stabilization, HDR tonemap | ✅ tested (stabilize/HDR/ramp: code paths run, not fixture-tested) | real MP4s; cache reuse asserted |
| Motion graphics engine (16 components, 6 type systems), Devanagari/Hinglish | ✅ tested | Hindi typography film; G01 no tofu; visual review of frames |
| Audio: buses, cleanup, sidechain ducking, two-pass loudness | ✅ tested | −14.0±1 LUFS, TP ≤ −0.5 dBTP asserted; determinism test ×5 |
| QC, review packets and rubric recording | ✅ tested | QC caught 9 real defects during the build (see CHANGELOG) |
| Revisions, immutable versions, approval locking, diffs | ✅ tested | v1 preserved, parent/diff asserted, read-only after approve |
| Delivery: Final, SRT/VTT, OTIO (roundtrip), EDL, ProRes 4444 graphics layer, manifest | ✅ tested (OTIO/EDL import into an NLE: **unverified**) | |
| Learning: scoped records, promotion, counterexamples, rollback, reset, stats | ✅ tested | lifecycle test; stats from recorded events |
| Heuristic autoplan (montage / talking head / typography) | ✅ run | validated plans; clearly labelled heuristic |
| Local placeholder TTS (macOS say) | ✅ tested | ASR fixture |
| Faceless explainer engine (Remotion 4.0.550): word-anchored scenes, 18 components, 5 themes, karaoke captions, QC X01–X06 | ✅ tested | `tests/test_explainer_*.py`: ±1-frame word sync on render, determinism (framemd5), cache, failure leaves no cache, −14 LUFS, component gallery in the two original themes and scene stills across five themes |
| Explainer layouts, titles and optional branding | ✅ tested | Progress off/on checked in rendered pixels. Portrait and landscape layout fixtures, full-frame backgrounds, custom boxes and scene transitions. 46.3 s Race_Condition preview passed QC with the same timings for 8 scenes and 14 elements. |
| Roman Hinglish captions from Devanagari ASR + corrections | ✅ tested (unit) | ITRANS + glossary; corrections survive re-transcription |
| Transcript-vs-audio sync measurement (`sync-check`) | ✅ tested on synthetic speech | median error < 25 ms on placed `say` words; **not yet measured on the user's real VO** |
| Voice cleanup (`voice`): auto pause/filler cuts, approved retake cuts, remapped transcript, click-free joins | ✅ tested | `tests/test_voice.py`: kept words within 1 frame of their onset in the cut audio (placed synthetic speech), no clicks, decisions persist, deterministic rebuild, original untouched |
| AI denoise (DeepFilterNet 0.5.6) | Installed locally and tested | Noise floor dropped at least 10 dB on a synthetic fixture. Reinstall with `setup.sh --denoise`. |
| Scene kit (weather / mover / crowd / place) + custom components | ✅ tested | gallery renders + visual review both themes; custom component registered and rendered |
| Automatic sound design (UI, ambience, mood bed; synthesized, license-free) | ✅ tested (measured, **not listened to**) | cue frames, spans, collapse, overrides; voice dominance ≤ 1.5 LU (mutation-checked); loop seams; determinism |
| Pixabay stock search and fetch | ✅ tested with stubbed API and live search | SafeSearch, 24 h cache, 429 retry, thumbnail PNG, rendition choice, atomic download, no key persisted, real video overlay at a spoken word |
| Per-version license manifest, credits and sources CSV | ✅ tested | local tables, provenance, generated sounds, own media, bundled resources, actual motion text faces, two deliveries with isolated reports |
| T16 commercial rights | ✅ tested | pass, unknown warning, restricted and Freesound failure, explicit personal plan |
| Freesound CC0 fetch | ✅ tested with stubbed API; **live API untested** (needs FREESOUND_API_KEY) | CC0-only filter + re-check, provenance, key never written |
| 3D scenes (`scene3d`: text, phone, layers, globe) | ✅ tested | stills of all four kinds, repeatable frame, 15 s explainer rendered and passed QC |
| Multicam sync and angle switching | ✅ tested on synthetic sound, **not on real cameras** | offset within 20 ms, clock drift, speaker and cadence modes, unrelated sound refused |
| Kokoro narration and dubbing (Hindi, English) | ✅ tested (transcribed back, **not listened to**) | Hindi narration, English dub aligned to subtitles |
| Local AI images (FLUX.2 klein 4B) | ✅ run on this Mac | 768×1344 in 52 to 75 s offline. Tests use a stub for the model |
| AI upscaling (Real-ESRGAN) | ✅ tested | no tile seams, clip with sound. 26 ms per tile on Core ML, 648 ms on the CPU |
| Web page recorder | ✅ tested on local pages, **no public site tried** | click, type, zoom, scroll, missing target reported |
| Blender adapter | ⏸ optional, not installed | documented upgrade path |
| DaVinci Resolve API | ⛔ blocked | needs Resolve Studio running |
| Optional fal image generation | Simulated responses | Explicit opt-in, exact quote, concurrent budget reservations and synthetic provenance. Live billing unverified. |
| Local browser review | HTTP and JS unit tests | Range requests, timestamp persistence, proposal creation and simulated clicks. Studio browser checks are documented above. |
| Learning | Tested | User profiles, feedback proposals, idempotent scoring and seven advisory metrics. G07 measures sparse frames. |
| Licensed sound | Tested | Three music tracks and seven effects, automatic cues, audio mix and attribution. |
| Pexels and local search | Simulated Pexels and real local inference | Photos, videos, credits, cached metadata, local CLIP ranking. |
| Instagram and YouTube | Manual counts and simulated APIs | Latest post snapshots and per-profile median views by style and applied rule. Live account access unverified. |
| Studio refresh | Tested | Periodic discovery of externally rendered files while Studio is active. No autonomous editing or render triggers. |
| Tracking and speaker effects | Tested locally | Fixed-size template tracking, PPHumanSeg, behind-text and ProRes alpha overlay. No arbitrary rotoscoping, chroma key or optical-flow retiming. |

## Defects found by the system's own QC/visual review during the build (all fixed, most with regression tests)
1. Music silenced after dialogue ended (sidechain shortest-input EOF).
2. Non-deterministic `amix` truncation to the first clip (ffmpeg 9.1 threaded graph).
3. +6.6 dBTP overshoot from native AAC on a transient → AudioToolbox `aac_at`.
4. Missing BT.709 transfer tag → frame-level `setparams`.
5. Hindi ASR in Urdu script (base) → automatic model upgrade.
6. Lower third inside the Reels UI zone; captions colliding with lower thirds → layout rules.
7. Centered text shifted by asymmetric safe area; bar-chart values on tracks.
8. Captions breaking mid-sentence → clause/sentence-aware cue building.
9. Tempo reported for non-rhythmic audio → pulse confidence (onset contrast × periodicity).

## Known limitations / next actions
- Explainer: 60 s of 1080×1920 renders in ~35–70 s of Remotion time on this M1 Pro (measured 34.4 s for 1800
  frames of the component gallery, 68.9 s for a cold first render); any change re-renders the whole picture.
- Explainer sync on real Hinglish VO is unmeasured until the user's first recording (`rawcut sync-check`); if p90
  error > 2 frames, a local forced aligner is the planned follow-up.
- Emoji in explainer text use the system emoji font (not bundled; QC X05e flags them).
- NLE import of `.otio`/`.edl` untested (no NLE on this machine) — test in Resolve/Premiere.
- Stabilization, HDR tone-mapping and speed ramps run in code paths but lack dedicated fixture assertions.
- Motion smoothness, lip sync and audio phrasing cannot be judged from stills; reviews say so.
- Platform safe areas/max durations are configurable defaults marked `verified: false`.
- Real-footage acceptance: run the golden path on your own Project_A to calibrate shot-scoring weights.
- Possible upgrades include a Blender adapter, YuNet face detector, stems export and a folder watcher.
