# Quality assurance — a render is not finished until inspected

Status ladder (never skip, never fabricate): `technical_pass` (QC measured) → `creative_reviewed` (separate
review recorded with evidence) → `user_approved` (user said so) → `delivered` (copied to Final with manifest).

## Fixing common QC failures
| Check | Likely cause | Smallest fix |
|---|---|---|
| T09 unintended black | gap/black source frames; clip range hits a fade-out | trim `in/out`; check analysis `black` events |
| T10 frozen footage | static source or source shorter than range (tpad cloned frames) | verify source duration; shorten clip |
| T11 loudness off | silent timeline expected audio; extreme dynamics | check mix in waveform; gain staging; `loudness` target |
| T12/T13 peaks | transient overs after encode | keep `aac_at`; lower SFX gain; true-peak target −1.5 |
| T14 silence under music | music shorter than timeline; wrong `in` | extend/loop music choice; set `in` |
| T15 A/V length | mix truncated | report as engine bug (mix pads every clip; should not recur) |
| T16 asset licensing | unknown rights, non-commercial license or Freesound API terms | check [asset rights](../workflows/edit.md#asset-rights), record evidence or replace the asset |
| G01 tofu | font lacks glyphs | add a covering font to `03_MISC_ASSETS/Fonts` or change family |
| G02 safe area | position slot near UI chrome; long words | use slots; `max_width`; smaller size |
| G03 small text | too many words for the space | cut words, not size |
| G04 hold | too many words or too short a beat | lengthen beat or cut words |
| G06 collision | overlapping components (often during transitions) | re-anchor (`@clip+0.4`), end earlier, move slot |
| C01 reading speed | dense speech | `max_chars`, allow 2 lines, or editorial shortening (as on-screen text, not captions) |

## Defect record (in review YAML `issues`)
`{id, range, severity: critical|major|minor, evidence, cause, fix, stages}`. Critical = wrong/broken deliverable
(wrong project, missing audio, tofu, offensive mistranslation, rights problem). Major = viewer-visible quality
problem. Minor = polish.

## Limits — say them
Stills cannot prove motion smoothness, lip sync, audio phrasing or flicker. When those matter, state that they
were not verifiable from frames (or extract more frames around the moment with `$R review` dense packets).
Bounded loop: max 3 automatic revisions, then report remaining issues and options.
