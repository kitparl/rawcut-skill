# Compositing, reframing, VFX & missing assets

**Verified capabilities** (tested): fill/fit/blur-fill geometry; static and keyframed reframing (faces via
OpenCV Haar detection → saliency fallback, median filter + dead-zone/speed-limited "camera operator");
subpixel punch-in/pan (ffmpeg `perspective`, cubic); PiP / split screen with rounded corners (alpha mask);
cutaways on V2; xfade transitions; freeze frames; speed and linear speed ramps; vid.stab stabilization;
HDR→SDR tone-mapping. See [VFX commands](../workflows/studio.md#speaker-cutouts-and-tracking) for local
template tracking with box coordinates, person segmentation, transparent overlays and titles behind a speaker.

Unsupported effects include arbitrary object rotoscoping, tracking for attached graphics,
chroma key, optical-flow slow motion, sky replacement, 3D camera tracking. If asked, say so and offer the
closest honest alternative (e.g. a callout with a fixed target, a speed ramp instead of optical flow).

## Reframing 16:9 → 9:16
`focus: auto` per clip. Check the overview sheet: subject cut off? → set a static `focus` or `[x, y]`, use
`blur_fill` for wide group shots, or choose a different shot. Never stretch. If crucial content can't fit
(two people at frame edges), say so and pick: split_top/split_bottom overlays, blur_fill, or a cut between them.

## Missing assets  {#missing-assets}
Use authorized project media and licensed local stock first. For real cutaways follow
[automatic stock selection](../workflows/edit.md#automatic-stock). Fall back to procedural graphics or
typography when no shot fits. See [budgeted image generation](../adapters/generation/README.md) for authorized requests.
Write a shot spec first (purpose, composition, action, duration, aspect, style continuity, exclusions).
Narration without a recording: [`$R tts`](../workflows/studio.md#narration-and-dubbing) uses local Kokoro voices, or macOS `say`
as a rough placeholder. Always disclose it as synthetic. Free stills: [`$R image`](../workflows/studio.md#local-images-and-upscaling). No voice or likeness cloning without explicit permission from the person.
