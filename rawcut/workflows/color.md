# Color — normalize first, then grade with intent

**Technical normalization (automatic, per clip):** sources are converted to BT.709 SDR with the correct input
matrix (BT.601 SD, BT.709 HD, BT.2020); PQ/HLG HDR is tone-mapped (zscale linear → hable → BT.709) only when
transfer metadata is known. Log footage without a verified camera LUT is **not** guessed — say so and ask for
the camera/LUT. Output is tagged BT.709 (frames and container).

**Shot matching:** `style.match_exposure: true` nudges each clip's exposure toward the median measured luma
(±0.06, from analysis samples). Check the overview sheet for remaining mismatches; fix per clip with
`grade: {exposure, temperature, tint}`.

**Creative grade:** `style.grade` (global) or per-clip `grade`. Presets (`$R presets`): neutral_clean,
warm_film, teal_orange, moody, luxury_matte, mono_contrast, vivid_social, cool_clean, golden_hour, none.
Adjustments: exposure (−0.2..0.2), contrast (0.8..1.3), saturation (0..1.5), gamma, temperature (−1..1),
tint (−1..1), vignette (0..1), sharpen, grain.

Rules: protect skin tones and brand/product colors (check them on frames); grain and sharpening only when
intentional; never stretch, never double-transform; one coherent look per piece unless contrast is the idea.
QC/visual review: crushed blacks, clipped highlights, banding on gradients (cards are dithered), color shifts
between cuts.
