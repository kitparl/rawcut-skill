# Analyze — measure, then look

```bash
$R analyze -p P                       # standard: shots, black/freeze, blur/exposure, faces, loudness, beats, contact sheets
$R analyze -p P --transcribe          # + local ASR with word timestamps (faster-whisper; Hindi auto-upgrades to 'small')
$R analyze -p P --level deep          # denser sampling
$R analyze -p P --asset <id|path> --range 120-300   # long footage: detailed pass on a region only
```

What you get (`.studio/projects/P/analysis/`):
- `<asset>.json` — events (scene cuts, black, freeze, silence, EBU R128 loudness), per-sample metrics
  (luma, contrast, saturation, sharpness, clipping, motion, faces, edge centroid), shots with heuristic
  `score` + `flags` (`mostly_black`, `frozen_or_static`, `soft_or_blurry`, `underexposed`, `overexposed`,
  `clipped_highlights`, `very_high_motion_or_shake`, `very_short`) and `reasons`.
- `<asset>_contact.jpg` — one tile per shot with time range and score. **Open these images.** They are how
  you actually see the footage; the scores cannot tell a great moment from a boring one.
- `summary.json` — ranked candidate selects across assets, music BPM, transcripts.
- `transcripts/<asset>.<model>.json` — words with `s`/`e`/`p` (probability), `filler`, `low_confidence`,
  `verify` (numbers). Low-confidence words and names must be checked before captions ship.

## How to read it
- Flags are evidence, not verdicts: a "frozen" shot may be a deliberate locked-off frame; "soft" may be
  shallow depth of field. Confirm on the contact sheet.
- VFR sources are conformed to the timeline rate at render; `vfr.measured=true` means it was measured from
  packet timestamps.
- HDR (PQ/HLG) sources are tone-mapped to BT.709 at render; log footage without a known camera LUT is left
  technically neutral — say so.
- Beat grids are only used when `reliable_pulse` is true (onset contrast × periodicity); speech and tones have none.
- Hindi ASR: tiny/base models often output Urdu script — the engine re-runs with `small` automatically and
  flags `script_mismatch` if it persists.

## Then
Write a short selects list in your head or in `creative_plan.md`: strongest moments (with source ranges),
unusable segments, story beats, quotes worth keeping (verbatim, in context).
