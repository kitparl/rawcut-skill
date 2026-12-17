# Voice cleanup: AI noise removal + auto-cut — design

Date: 2026-12-17 · Status: approved in chat (user: "dono banao"; then asked to start) · Follows the faceless
explainer engine (`2026-12-16-faceless-explainer-engine-design.md`)

## Intent and why
The user is a solo creator. They record Hinglish voiceovers on an iPhone and do not want to hire an editor or
edit audio by hand. They want two things:
- A noisy recording should come out clean.
- Long pauses, filler sounds and fluffed lines should be removed automatically.

The explainer picture is timed to the spoken words, so after any cut the animation timing must follow the cut
audio automatically.

## Decisions
These came from the user, or are Claude's calls that the user saw and did not object to.
1. **Pauses and fillers are cut automatically. Repeated lines need the user's yes.** *(User decided)*
   - Pauses longer than 0.6 s are shortened to 0.25 s, not removed.
   - Only pure filler sounds are cut: umm, uh, hmm, aaa (and their Devanagari ASR spellings).
   - Meaningful words are never auto-cut: "matlab", "basically", "like", "so", "toh".
2. **Repeated lines.** The tool detects a restarted phrase: the same 3+ normalized words said again within
   ~8 s. It lists each candidate with both versions and times. The earlier attempt is cut only after the user
   approves that candidate (`rawcut voice -p P --approve 2`). *(User decided: ask)*
3. **Cut representation.** The tool writes a derived "clean voice" WAV plus a cut list (JSON). The original
   recording is never modified. *(Claude's call)*
   - The derived file is a normal workspace asset under `03_MISC_ASSETS/<P>/voice/`.
   - Its file name is keyed by the source hash plus the cut and denoise settings.
   - Its transcript is the source transcript with times remapped through the cuts, so no second ASR run is
     needed.
   - The explainer, captions and sync-check use it as one continuous take, unchanged.
4. **Click-free cuts.** Each cut gets a 15 ms crossfade. *(Claude's call)*
5. **AI noise removal.** *(Claude's call)*
   - Engine: DeepFilterNet standalone binary `deep-filter` v0.5.6 for macOS arm64 (~28 MB). The license must
     be confirmed before download; the repo states MIT/Apache.
   - It is installed by `setup.sh --denoise` after asking, and runs locally only.
   - Auto mode: measure the noise floor (quietest 10% of 50 ms frames). Apply AI denoise only when the noise is
     above −50 dBFS or the SNR is below 25 dB. On clean audio it is skipped, because it can make speech sound
     processed.
   - The user can force it with `--denoise on|off|auto` (default `auto`).
   - Fallback when the binary is missing: ffmpeg `arnndn` (RNNoise) with a bundled model, or nothing, with a
     warning.
   - The light/strong ffmpeg cleanup at mix time is unchanged.
6. **Order of operations.** Denoise, then cut. The transcript comes from the original recording: the source
   transcript is reused, and the denoised audio only replaces the sound. *(Claude's call)*
7. **Disclosure.** Every cut and the denoise decision are recorded in the cut list and reported in chat.
   Undo any cut by number (`--restore 3`); this rebuilds the derived file. *(Claude's call)*

## Goals
- `rawcut voice -p P [--asset A] [--denoise auto|on|off] [--approve N]… [--restore N]… [--reject N]…` produces
  or updates the clean voice and prints the cuts plus any pending repeated-line questions.
- An explainer plan can point `voice:` and `audio.voiceover` at the clean asset. The workflow does this by
  default.
- Word timing after cuts stays frame-accurate: every kept word's remapped start lands within 1 frame of the same
  word in the cut audio. Tested with synthetic placed speech.
- No audible clicks at cuts. Tested by checking for sample discontinuities at cut points.

## Non-goals
- Cutting picture or footage. That is project 2 (talking head), which can reuse the cut list later.
- Removing music or bleed from the recording.
- Voice enhancement or EQ beyond the existing cleanup.
- Any cloud service.

## Anti-goals
- Cutting a meaningful word or a deliberate repetition without the user's yes.
- Modifying the original recording.
- Silent changes: every cut is listed.

## Constraints
- Local only. Ask before the binary download. Record the license in `assets/LICENSES.md`.
- Rawcut rules hold: workspace path confinement, immutable originals, honest measured/inferred reporting.

## Approaches considered
| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Derived clean-voice file + cut list; transcript remapped | Everything downstream unchanged; undo by rebuilding | **Chosen** |
| B | Plan-level VO segments (many voiceover items) with timeline remap | Flexible, but complicates compile, captions and mix | Rejected |
| Noise 1 | DeepFilterNet binary (28 MB, no Python/torch) | Best quality per size; download needed | **Chosen** |
| Noise 2 | ffmpeg `arnndn` RNNoise | Already in ffmpeg; older and weaker | Fallback |
| Noise 3 | DeepFilterNet Python package (torch) | Large install | Rejected |

## Left to the builder
- Exact repeated-phrase matching details within the rule above.
- File layout of the new module, the JSON shape of the cut list, and the noise thresholds' exact measurement
  code.
