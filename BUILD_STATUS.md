# BUILD_STATUS — rawcut 0.1.0 (2026-12-10)

Environment: macOS 27.0.1 arm64 (M1 Pro, 16 GB), ffmpeg 9.1 (Homebrew ffmpeg-full, keg-only), Python 3.12.16
venv (uv), Pillow 13 + raqm 0.11/HarfBuzz 14.5 (via Homebrew fribidi), OpenCV 4.14, faster-whisper 1.2.1,
OpenTimelineIO 0.18.1. Skill installed: `~/.claude/skills/rawcut → rawcut/` (symlink).

**Test evidence:** `rawcut/bin/rawcut-test` → **27 passed** (unit + integration + ASR), ~90 s.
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
| QC (23 checks) + review packets + rubric recording | ✅ tested | QC caught 9 real defects during the build (see CHANGELOG) |
| Revisions, immutable versions, approval locking, diffs | ✅ tested | v1 preserved, parent/diff asserted, read-only after approve |
| Delivery: Final, SRT/VTT, OTIO (roundtrip), EDL, ProRes 4444 graphics layer, manifest | ✅ tested (OTIO/EDL import into an NLE: **unverified**) | |
| Learning: scoped records, promotion, counterexamples, rollback, reset, stats | ✅ tested | lifecycle test; stats from recorded events |
| Heuristic autoplan (montage / talking head / typography) | ✅ run | validated plans; clearly labelled heuristic |
| Local placeholder TTS (macOS say) | ✅ tested | ASR fixture |
| Remotion / Blender adapters | ⏸ optional, not installed | documented upgrade path |
| DaVinci Resolve API | ⛔ blocked | needs Resolve Studio running |
| Cloud generation (image/video/voice) | ⛔ not configured by design | requires explicit authorization + key |
| Folder watcher | ⏸ not implemented | manual invocation is the supported path |
| Rotoscoping, object tracking, chroma key, optical flow | ❌ not implemented | stated in `modules/vfx-and-compositing.md` |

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
- NLE import of `.otio`/`.edl` untested (no NLE on this machine) — test in Resolve/Premiere.
- Stabilization, HDR tone-mapping and speed ramps run in code paths but lack dedicated fixture assertions.
- Motion smoothness, lip sync and audio phrasing cannot be judged from stills; reviews say so.
- Platform safe areas/max durations are configurable defaults marked `verified: false`.
- Real-footage acceptance: run the golden path on your own Project_A to calibrate shot-scoring weights.
- Possible upgrades: Remotion/Blender adapters, YuNet face detector, stems export, folder watcher.
