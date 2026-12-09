# Footage intelligence — selecting moments

Measured by the engine: shots (scene cuts), black/freeze, sharpness (Laplacian variance relative to the
clip), exposure (mean luma, clipping), saturation, contrast, motion energy, faces, audio activity, loudness,
speech words. Scored heuristically (technical usability, visual activity, faces). **Seen by you:** content,
emotion, composition, performance, continuity — from contact sheets and review frames.

Selecting:
- Start from purpose, not score: the strongest *story* moment for each beat, then the cleanest take of it.
- Prefer shots with motion that starts/ends inside the clip (cut on action); trim dead frames at heads/tails
  (camera settling, operator moves).
- Talking heads: choose takes by line delivery (transcript + audio activity), cover jumps with B-roll overlays
  or alternating framing; keep breaths that carry meaning.
- Avoid repetitive B-roll (same angle twice in a row), continuity jumps (props, light), and shots flagged
  soft/over-exposed unless they're intentional.
- Long footage (minutes–hours): index at low cost first (`--level quick`), read transcripts and sheets, then
  `--asset X --range a-b` for detailed passes around candidate regions.
- Quotes: preserve meaning and context; never splice words into a claim the speaker didn't make; flag
  possible factual inconsistencies for the user instead of "fixing" them.
