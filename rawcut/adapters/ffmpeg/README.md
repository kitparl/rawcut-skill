# FFmpeg adapter (baseline, verified)
Discovery order: `$RAWCUT_FFMPEG` → Homebrew keg `ffmpeg-full` → `ffmpeg` on PATH.
Used filters: scale/crop/pad/perspective/xfade/overlay/alphamerge/setparams, zscale+tonemap (HDR),
vidstabdetect/vidstabtransform, rubberband/atempo, loudnorm/ebur128/astats, sidechaincompress, afftdn, deesser,
blackdetect/freezedetect/scdet/silencedetect, showwavespic. Encoders: libx264, prores_ks, aac_at/aac.
Degraded modes: no zscale → HDR warning (colors wrong, flagged); no vid.stab → `deshake`; no rubberband →
atempo chain; no aac_at → native aac (QC true-peak check guards it).
Known workarounds (tested): native `aac` overshoot (+6.6 dBTP) → prefer `aac_at`; amix early-EOF truncation →
pad every clip + single-threaded audio graph; frame color tags → `setparams`.
