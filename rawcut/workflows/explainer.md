# Faceless explainer (animated tech reel) — voice first

Use for reels/shorts with no camera: UI mocks, diagrams, dot icons, karaoke captions, all timed to the user's
voice. Engine: Remotion (`setup.sh --remotion`; license free for individuals / orgs ≤ 3 people).
Looks: `mono-dot` (black, dot-matrix icons, blue accent) and `neon-hud` (dark green, neon glow, red problem /
green solution states). Series name, handle and accent live in `03_MISC_ASSETS/brand.yaml`
(copy `templates/brand/brand.yaml`; placeholders until the user decides).

## Steps
1. **Voice.** The user records the VO (Hinglish is fine). Put it in `01_RAW_CLIPS/<P>/`. No VO yet → a draft may
   use `$R tts` (macOS `say`, synthetic, **disclosed**), then re-time when the real VO arrives.
2. `$R ingest -p P` → `$R analyze -p P --transcribe --language hi` (model ≥ small writes Devanagari; the engine
   converts it to Roman Hinglish with `config/hinglish_glossary.yaml` + `03_MISC_ASSETS/glossary.yaml`).
2b. **Clean the voice:** `$R voice -p P` → AI denoise when the take is noisy (DeepFilterNet, local; `--denoise
   on|off` to force), pauses > 0.6 s shortened to 0.25 s and pure fillers (umm/uh/hmm/aa) cut automatically —
   never "matlab/like/basically". Lines said twice are **questions for the user**: show both versions, then
   `--approve N` (cut the first) or `--reject N` (keep both). `--restore N` undoes an automatic cut. The original
   is untouched; the clean WAV in `03_MISC_ASSETS/<P>/voice/` has its own remapped transcript — use it for
   `voice:` and `audio.voiceover` and for `words`/`sync-check` below (`--asset <clean path>`).
3. `$R words -p P` — Roman word list with times; `LOW` marks low-confidence words. Fix mishearings with
   `--fix "OLD@SECONDS=NEW"` (stored per project, survives re-transcription). Check names and numbers.
4. `$R sync-check -p P` — measured transcript-vs-audio word timing. p90 ≤ 67 ms (2 frames) → trust word
   anchors; larger → say so, and anchor key beats a few frames late/early by hand (`in: 12.40`).
5. **Script the picture.** Copy `templates/plans/explainer_template.yaml` to `plans/draft.yaml`. One idea per
   scene; a scene starts on a spoken word (`on: "word:atomic"`); every element appears on the word that names it
   (`in: "word:database"`, `"word:cache#2"` for the 2nd time it is said, `"s2.end-0.5"`, seconds). Diagram nodes /
   edges / map pins take `in:`; chat messages / list rows take `at:`. Give each choice a `note:`.
   - Hook in the first scene (a `title_card` problem statement or the bug in one picture).
   - `state: problem` / `solution` scenes color the whole frame; use them for the turn of the story.
   - Data components (`counter`, `bar_chart`, `line_chart`, `social_card`) need `source:` or `illustrative: true`
     (shows an ILLUSTRATIVE label). Never fake real-company numbers or quotes.
   - No third-party logos by default: generic glyphs + the brand's name in text.
6. `$R build -p P --plan plans/draft.yaml` → errors name the element and the word (ambiguous words list every
   occurrence with its time).
7. `$R render -p P --preview` → `$R review -p P` → **look at the events sheet** (X01–X06 cover safe area, text size,
   hold time, caption band, glyphs, illustrative labels). Motion and sync can't be judged from stills: say so,
   or scrub with `$R studio-preview -p P` (local Remotion Studio, nothing uploaded).
8. Changes in chat → `$R revise -p P --instruction "..."` → minimal edit of `plans/draft.yaml` → build → render.
9. Final: `$R render -p P` → `$R review -p P` → `$R deliver -p P --version N` (MP4 + Roman SRT/VTT).

Rendering cost (M1 Pro, measured): ~35–70 s of Remotion time per 60 s of 1080×1920 video, plus mix and encode.
The whole picture is one cached segment: any change re-renders the full explainer.
