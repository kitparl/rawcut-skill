# Compositing, reframing, VFX & missing assets

**Verified capabilities** (tested): fill/fit/blur-fill geometry; static and keyframed reframing (faces via
OpenCV Haar detection → saliency fallback, median filter + dead-zone/speed-limited "camera operator");
subpixel punch-in/pan (ffmpeg `perspective`, cubic); PiP / split screen with rounded corners (alpha mask);
cutaways on V2; xfade transitions; freeze frames; speed and linear speed ramps; vid.stab stabilization;
HDR→SDR tone-mapping. **Not implemented** (don't claim): rotoscoping, object tracking for attached graphics,
chroma key, optical-flow slow motion, sky replacement, 3D camera tracking. If asked, say so and offer the
closest honest alternative (e.g. a callout with a fixed target, a speed ramp instead of optical flow).

## Reframing 16:9 → 9:16
`focus: auto` per clip. Check the overview sheet: subject cut off? → set a static `focus` or `[x, y]`, use
`blur_fill` for wide group shots, or choose a different shot. Never stretch. If crucial content can't fit
(two people at frame edges), say so and pick: split_top/split_bottom overlays, blur_fill, or a cut between them.

## Missing assets  {#missing-assets}
Order of preference: 1) reuse authorized project footage/stills (freeze, punch-in, crop) · 2) procedural
graphics/typography (built in) · 3) licensed stock the user provides (`03_MISC_ASSETS/Stock_Assets`, record
license) · 4) generation through a user-authorized adapter (none configured by default; `adapters/generation/`).
Write a shot spec first (purpose, composition, action, duration, aspect, style continuity, exclusions).
Placeholder narration: `$R tts` (macOS `say`, robotic) — always disclosed as synthetic, replaced before
publishing. No voice or likeness cloning without explicit permission from the person.
