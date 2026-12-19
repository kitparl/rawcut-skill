# rawcut — an AI video editing & production studio for Claude

Drop footage into four folders, tell Claude what you want in one sentence, get a rendered, reviewed video —
with captions, music, typography, an editable handoff, and a studio that remembers what you liked.

```
"Make a premium 30-second reel from Project_A, inspired by its reference. Hindi captions, clean typography."
```

Claude acts as creative director, editor and reviewer; the `rawcut` engine does the deterministic work
(probing, analysis, frame-exact timeline compilation, rendering, QC, exports, knowledge storage).

## Setup  {#setup}
```bash
brew install ffmpeg-full fribidi          # macOS (ffmpeg-full: vid.stab, zscale, rubberband, libass…)
./setup.sh                                # creates .venv (Python 3.12 via uv if available) + deps, runs doctor
bin/rawcut init --workspace ~/Video_Editing_Workspace
../install.sh                             # from the repo root: symlink into ~/.claude/skills/rawcut
```
Linux: install ffmpeg + libfribidi from your distro, then `./setup.sh`. `bin/rawcut doctor` shows what works.

For automatic stock footage and images, sign in to [Pixabay](https://pixabay.com/api/docs/) and set
`PIXABAY_API_KEY` in the environment that runs rawcut. Keep the key out of plans and config files.
`bin/rawcut doctor` shows availability. Without a key, editing still works with local media and graphics.
See [automatic selection and license table format](workflows/edit.md#automatic-stock).

## Review and production tools

[Rawcut Studio](workflows/dashboard.md) is the primary visual interface. Run `preview` or
`bin/rawcut dashboard`. For an existing macOS installation run `sh scripts/install-preview.sh` once.
Use `preview --status` and `preview --stop` for the workspace server. Run `bin/rawcut context -p P`
to find pending revision briefs. The single-render command below remains available.

See the [command guide](workflows/studio.md) for setup, examples, privacy and limitations.

- Start a timestamped video review with `bin/rawcut review -p Project_A --serve`. Open the printed link.
- Set a preference profile with `intake --user NAME`. Feedback proposes rules and approved thresholds become QC warnings.
- Use `setup.sh --vision` for local semantic footage search and speaker cutouts. Use `setup.sh --denoise` for DeepFilterNet.
- Optional and local: `setup.sh --voice` (Hindi and English narration, dubbing), `--upscale` (AI upscaling) and `--images` (free AI images on Apple Silicon, 4.6 GB). See [production tools](workflows/studio.md).
- Run `bin/rawcut sound library` to browse licensed recordings and `bin/rawcut presets` to see themes.
- Optional integrations include Pexels, Instagram and YouTube metrics, and [budgeted image generation](adapters/generation/README.md).

## The workspace
```
Video_Editing_Workspace/
├── 01_RAW_CLIPS/<Project>/          footage, images, optional brief.md / project.yaml
├── 02_REFERENCE_VIDEOS/<Project>/   references (+ Global_Style_References/)
├── 03_MISC_ASSETS/                  <Project>/, Music/, SFX/, Voiceovers/, Fonts/, Logos/, Brand_Assets/, Stock_Assets/
├── 04_OUTPUT/<Project>/             Drafts/ Final/ Editable_Project/ Captions/ Reports/
└── .studio/                         managed state: projects, cache, knowledge, logs, backups
```
Originals are never modified. Versions are never overwritten. Spaces, Unicode and Hindi file names are fine.

## Talking to it (examples)
- "Edit Project_A into a cinematic 60-second video. Use its reference video. You decide everything else."
- "Create a 30-second kinetic typography ad from this script. No footage. Premium, not generic."
- "Take Project_B's 40 minutes and make three distinct 45-second reels, each with its own hook."
- "Make an educational Hindi explainer with animated diagrams and captions."
- "Here's my voiceover on race conditions — make a faceless neon-hud explainer; the DB should appear when I say database." (needs `setup.sh --remotion`; see `workflows/explainer.md`)
- "Analyze the references and build a style profile — don't render."
- "Revise the approved reel: keep the visuals, replace the music."
- "Approved." → Claude records your approval (only when you say it) and delivers.
- "Remember: for Aurum, no whip transitions ever." → stored as a brand-scoped preference.

## What you get per project
`04_OUTPUT/<P>/Drafts/` previews and full renders · `Final/vNNN/` master, license report, credits and sources CSV · `Captions/` SRT+VTT ·
`Editable_Project/` canonical timeline, plan, `.otio`, `.edl`, optional ProRes 4444 graphics layer ·
`Reports/` creative plan, QC reports, review contact sheets, revision history, delivery manifest.

## Approving, revising, learning
- Ask for changes in plain words; every change is a new version with a diff, older versions stay.
- Say "approve v3" to lock it. Claude never assumes approval.
- Feedback becomes scoped knowledge (brand/genre/platform/project), promoted only with evidence or your
  confirmation. Inspect/edit/delete it: `bin/rawcut learn list|show|retire|delete|export|reset --yes`.
  Stats (`learn stats`) are computed from recorded events only.

## CLI (deterministic engine)
`bin/rawcut --help` — doctor, init, new-project, ingest, analyze, reference, intake, context, autoplan, build,
validate, render, review, revise, diff, timeline, approve, deliver, status/resume, presets, fonts,
motion-preview, stock, sound, vfx, multicam, capture, image, upscale, tts, dub, analytics, generate, learn …. The CLI never pretends to do creative reasoning; plans come from Claude (or the
clearly-labelled heuristic `autoplan`).

## Tests
`bin/rawcut-test` runs the Python suite. `node tests/review_client.mjs` tests review interactions with a simulated DOM. Integration tests
generate original synthetic media, render real files and assert measured properties (loudness, peaks, sizes,
frame rates, glyph coverage, OTIO roundtrip, determinism).

## Troubleshooting
| Symptom | Fix |
|---|---|
| `doctor`: raqm unavailable / Hindi looks broken | `brew install fribidi`; run via `bin/rawcut` (sets DYLD_FALLBACK_LIBRARY_PATH) |
| `ffmpeg not found` | install ffmpeg(-full) or set `RAWCUT_FFMPEG=/path/to/ffmpeg` |
| No faces detected / `CascadeClassifier` missing | `uv pip install --python .venv/bin/python "opencv-python-headless<5"` |
| ASR slow first time | model download (tiny 75 MB … medium 1.5 GB) into `.studio/cache/models` (or `RAWCUT_MODELS_DIR`) |
| Hindi transcript in Urdu script | handled automatically (model ≥ small); check `script_mismatch` |
| `E_EXISTS` on render | outputs are never overwritten — use `--rerender` (new file) or a new version |
| `E_PROJECT_AMBIGUOUS` | use the exact project folder name |
| Workspace not found | `bin/rawcut init --workspace <path>` or set `RAWCUT_WORKSPACE` |

## Upgrade path
New NLEs, generators or motion engines plug in as adapters that consume the canonical timeline
(`schemas/timeline.schema.json`) — see `adapters/README.md`. Fonts: add licensed fonts to
`03_MISC_ASSETS/Fonts/`. Type systems: `templates/motion/type_systems.yaml`. Quality tiers and platform safe
areas: `config/`.

## Licenses
Bundled fonts are SIL Open Font License (see `assets/fonts/*/OFL.txt`). System fonts may be used locally;
their license for commercial video is your responsibility. Music/footage you add must be licensed by you.
