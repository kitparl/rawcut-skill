# Edit — author the plan, compile the timeline

The plan (YAML) is your creative decision in seconds and asset paths. `$R build` compiles it into an
immutable, frame-exact timeline version (integer frames; source times in µs), validates it and diffs it
against its parent. Template: `templates/plans/plan_template.yaml`. Schema: `schemas/plan.schema.json`.

```bash
$R autoplan -p P --style montage|talking_head|typography --duration 30   # optional heuristic draft
$R validate -p P --plan .studio/projects/P/plans/draft.yaml               # dry run
$R build    -p P --plan .studio/projects/P/plans/draft.yaml               # -> vNNN
$R timeline -p P --version latest                                         # summary
```
Write plans to `.studio/projects/P/plans/draft.yaml` (inside the workspace — required).

## V1 items (`video:` — sequential)
| key | meaning |
|---|---|
| `asset`, `in`, `out` | source clip range (seconds or "mm:ss.ms"); `duration` instead of `out` also works |
| `image`, `duration` | still (use `pan`/`punch_in` for a considered move, not by default) |
| `color` | `"#hex"` or `{gradient: {type: linear\|radial, angle, stops: [..]}, vignette, grain}` card |
| `freeze: {asset, at}`, `duration` | freeze frame |
| `id` | stable id — required if anything anchors to it |
| `fit` | `fill` (crop to frame, default) · `fit` (letterbox) · `blur_fill` (full frame on blurred self) |
| `focus` | `auto` (faces → saliency path with operator smoothing) · `0..1` · `[x, y]` |
| `punch_in` | `1.06` or `{from, to, ease}` (subpixel `perspective` zoom); `pan: {from:[x,y], to:[x,y]}` |
| `speed` / `speed_ramp: {from, to}` | constant (pitch-preserved audio) / ramp (audio muted) |
| `stabilize: true` | vid.stab two-pass |
| `grade` | preset name or `{preset, exposure, contrast, saturation, gamma, temperature, tint, vignette, sharpen, grain}` |
| `transition` | `{type, duration}` into this clip: dissolve, dip_to_black, dip_to_white, wipe_*, slide_*, smooth_*, zoom_in, blur, circle_open, radial, pixelize, fade_grays |
| `audio` | `own` (default) · `mute` · `{gain_db, lead, lag}` (J/L cuts) |
| `note` | why this shot, here, this long |

## Timing that survives edits — anchors
`at: "@hook+0.3"`, `end: "@endcard.end"`, `at: "@b.end-0.5"` work in `graphics`, `overlays`, `audio.sfx/voiceover`,
`markers`. Use them whenever text or SFX belong to a shot: beat sync and transitions move cuts.

## Other tracks
- `overlays:` cutaways / PiP / split: `{asset, in, out, at, layout: full|pip_top_right|split_top|{x,y,w,h}, radius, opacity, audio: mute|own}`.
  V1 audio continues under a cutaway (classic B-roll over A-roll).
- `graphics:` see `modules/typography-and-layout.md` for every component and prop.
- `captions:` `{enabled, source: transcript|file|cues, file, language, burn_in, style: clean|box|bold_highlight|minimal, word_highlight}`.
  Transcript captions follow the edit automatically (words are mapped through cuts, speed and J-cuts).
- `audio:` `music`, `voiceover`, `sfx` lists; `dialogue: {cleanup: none|light|strong}`; `loudness`; `silent: true` for intentional silence.
- `beat_sync: {enabled, tolerance, grid: beats|downbeats}` snaps V1 cut points to the music grid (only with a reliable pulse).
- `style:` `{type_system, overrides, grade, match_exposure, platform}`.

## Talking head
`$R analyze --transcribe` → `$R autoplan --style talking_head` gives jump cuts at pauses > 0.5 s with fillers
removed and alternating 1.0/1.1 framing to hide cuts. Then refine: cut to the strongest line first (hook),
remove repetition, keep meaning intact (never splice words to change a claim), add B-roll overlays over
weak picture, bold captions, end on the payoff line.

## Build output to check
Warnings (duration vs target, trimmed graphics, caption reading speed, beat-sync moves), the timeline
summary, and — for revisions — the diff and affected ranges.
