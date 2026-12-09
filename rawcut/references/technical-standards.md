# Technical standards & engine facts

| Area | Standard used | Notes |
|---|---|---|
| Time | integer frames at rational fps; source in µs | no float accumulation; VFR conformed with `fps` filter |
| Color | BT.709 SDR, tv range, tagged in frames + container | PQ/HLG tone-mapped via zscale+hable when metadata known |
| Video delivery | H.264 High, yuv420p, GOP 2 s, `+faststart` | premium crf 16 slow; master adds ProRes 422 HQ intermediates |
| Graphics | RGBA → yuva444p BT.709 → 4:4:4 overlay → 4:2:0 | prevents chroma bleed and brand-color shifts |
| Audio delivery | AAC 320k 48 kHz stereo (AudioToolbox `aac_at` preferred) | native `aac` showed +6.6 dBTP overshoots (ffmpeg 9.1) |
| Loudness | EBU R128 measurement, two-pass loudnorm (linear) | default −14 LUFS / −1 dBTP / LRA 11 — configurable |
| Mixing | every clip padded to timeline length before amix; single-threaded audio graph | fixes non-deterministic amix truncation |
| Captions | SRT/VTT, ≤2 lines, 0.8–5 s, ≤20 cps (Devanagari 16) | clean verbatim; translation never silent |
| Text shaping | HarfBuzz via Pillow raqm; cmap coverage via fontTools | per-cluster fallback; Devanagari never letter-spaced |
| Fonts | bundled OFL: Inter, Instrument Serif, Playfair Display, Anton, Space Grotesk, Noto Sans/Serif Devanagari, Mukta | system fonts usable but license is the user's responsibility |
| ASR | faster-whisper int8 CPU, word timestamps, VAD | Hindi needs ≥ small (auto) |
| Face detection | OpenCV Haar (opencv < 5) | detection only; no identity recognition |
| Interop | OTIO (roundtrip-verified), CMX3600 EDL (V1 cuts), ProRes 4444 alpha graphics | NLE import unverified here |

Loudness references: streaming/online −14 LUFS (common starting point), EBU R128 broadcast −23 LUFS, ATSC A/85
−24 LKFS. Platform UI safe areas change — verify before client delivery.
