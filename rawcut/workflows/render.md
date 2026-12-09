# Render

```bash
$R render -p P --preview                 # ½-res, fast encode; for review iterations
$R render -p P                           # full quality from originals (quality from intake; premium default)
$R render -p P --version 3 --quality master
$R render -p P --rerender                # new file (_r2) — never overwrites
```
Stages (each cached by content hash — revisions only redo what changed):
1. **Segments** — one normalized intermediate per V1/V2 clip: seek, speed/ramp, vid.stab, HDR tone-map,
   fill/fit/blur-fill geometry with static or keyframed reframe, grade, subpixel punch-in, CFR conform.
2. **Audio** — mix + two-pass loudness → `mixn_*.wav`.
3. **Compose** — concat/xfade join, overlays (rounded PiP via alpha), graphics engine piped as RGBA and
   composited in 4:4:4 with BT.709 conversion, encode H.264 High/AAC, faststart, BT.709 tags.
4. **Validate** — size, duration, audio present and same length; then atomic move into `04_OUTPUT/P/Drafts/`.

Outputs: `Drafts/P_vNNN_preview.mp4`, `Drafts/P_vNNN_<9x16>_<quality>.mp4`; render report in
`.studio/projects/P/renders/` (commands, timings, cache hits, warnings, graphics text-box report).

Quality tiers (`config/quality_profiles.yaml`): draft (crf 24/25, bilinear) · standard (crf 16/19, bicubic) ·
premium (crf 12 intermediates, crf 16 slow final, lanczos) · master (ProRes 422 HQ intermediates, crf 14).
4K: use `profile: vertical_4k|landscape_4k` only when sources justify it; no pointless upscaling.

Failures are structured (`E_RENDER`, `E_MISSING_MEDIA`, …) with stderr tails; the stage is marked `failed`
in state and logged to `knowledge/mistakes_and_fixes.jsonl`. Fix the cause (see `modules/quality-assurance.md`),
don't retry blindly.
