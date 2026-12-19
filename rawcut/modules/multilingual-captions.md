# Captions, Hindi/Hinglish & localization

**Accessible captions** = faithful to speech (clean verbatim: um/uh dropped), timed to words, exported as
SRT/VTT. **Editorial on-screen text** = shortened, designed graphics. Never present one as the other.

## Pipeline
1. `$R analyze -p P --transcribe [--language hi]` — faster-whisper locally, word timestamps + confidence.
   Hindi/Indic auto-upgrades tiny/base → `small` (tested: base wrote Hindi in Urdu script; a Devanagari
   prompt made base hallucinate). `script_mismatch` is flagged if it still happens.
2. Fix the transcript when needed: write `.studio/projects/P/transcripts/<asset>.edited.json` (same schema);
   it takes precedence. Always verify names, numbers and `low_confidence` words.
3. Plan: `captions: {enabled: true, source: transcript, burn_in: true, style: clean}` — cues follow the edit
   (cuts, speed, J-cuts). Cue rules: ≤ 2 lines, line length by orientation (vertical 24 chars), 0.8–5 s,
   split at pauses ≥ 0.55 s and sentence ends, prefer clause boundaries, ≤ 20 cps (Devanagari 16).
4. Styles: `clean` (white + soft shadow), `box` (plates), `bold_highlight` (caps, stroke, active word in accent —
   only when word timing confidence ≥ 0.6), `minimal`.

## Translation (never silent)
Requested caption language ≠ speech language → the engine refuses transcript captions and asks for a
translation file. Translate yourself (or with the user's translator), write
`04_OUTPUT/P/Captions/P_<lang>_translation.srt` with the *same timings*, mark it as a translation in the
creative plan, then `captions: {source: file, file: <that path>, kind: translation}`. Keep names/numbers exact;
flag idioms you adapted. For a spoken translation see [dubbing](../workflows/studio.md#narration-and-dubbing).

## Hinglish
Romanized Hindi stays Latin script unless the user wants Devanagari. Mixed-script lines render with per-cluster
font fallback (Latin + Devanagari in one line) and are QC-checked for missing glyphs. Never letter-space
Devanagari; never break inside a conjunct.

## Accessibility
Contrast ≥ 4.5:1 equivalent (shadow/plate), avoid covering faces/products (position `upper` when the subject is
low in frame), optional non-speech cues `[music]`, `[laughs]` when meaningful, speaker labels only when needed.
