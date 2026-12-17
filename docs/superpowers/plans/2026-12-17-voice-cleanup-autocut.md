# Voice Cleanup (AI Denoise + Auto-cut) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `rawcut voice -p P` turns an iPhone voiceover into a clean, tightened "clean voice" asset with a
remapped transcript. Pauses and fillers are cut automatically, repeated lines are cut only after the user
approves, and AI denoise runs when the recording is noisy. The explainer then uses this asset as one continuous
take.

**Architecture:**
- A new module `rawcut.voice` has four parts:
  - `noise.py`: measure the noise and denoise with the DeepFilterNet binary
  - `cuts.py`: plan pause, filler and repeat cuts from words
  - `edit.py`: render kept segments with 15 ms crossfades, remap the transcript and corrections, ingest the
    derived WAV
  - a decisions file at `.studio/projects/P/voice/<asset>.json`
- The original file is never touched.
- The explainer pipeline is unchanged: it simply points at the derived asset.

**Tech Stack:** Python 3.12, ffmpeg-full, `deep-filter` 0.5.6 (macOS arm64 binary), numpy, pytest.

**Spec:** `docs/superpowers/specs/2026-12-17-voice-cleanup-autocut-design.md`

## Global Constraints
- Pause rule: a gap longer than 0.6 s is shortened to 0.25 s.
- Fillers (auto-cut): `um, umm, uh, uhh, uhm, erm, er, hmm, hm, mm, ah, aa, aaa` plus Devanagari
  `अं, उम्म, हम्म, अ, आ, अअ`.
- Never auto-cut: `matlab, basically, like, so, toh, means, actually`.
- Repeats: the same ≥ 3 consecutive normalized words said again, with the second start ≤ 8.0 s after the first.
  They are pending until approved.
- Crossfade 15 ms at every cut.
- Denoise `auto`: apply when the noise floor (10th percentile of 50 ms RMS frames) > −50 dBFS OR SNR
  (90th − 10th percentile) < 25 dB. Modes `auto|on|off`.
- Binary: DeepFilterNet `deep-filter` v0.5.6 aarch64-apple-darwin. Ask before downloading; confirm the license.
  Install to `rawcut/vendor/deep-filter` (gitignored). Missing binary → no AI denoise, with a warning (ruling:
  no RNNoise model is bundled).
- The original recording is never modified. Derived outputs go in `03_MISC_ASSETS/<P>/voice/`.
- Timing: each kept word's remapped start is within 1 frame (33 ms at 30 fps) of its position in the cut audio.

## Review Focus
1. **Two takes of the same line where the second is a deliberate emphasis.** It must stay pending and never be
   auto-cut. Test: Task 2, `test_repeats_are_pending_not_cut`.
2. **A cut inside a word, or a cut range that overlaps another cut.** The user expects merged, non-overlapping
   cuts and no cut through a kept word. Test: Task 2, `test_cuts_merge_and_never_split_kept_words`.
3. **Re-running `voice` after approving cuts.** Approvals and restores must persist, and the derived file must be
   rebuilt deterministically. Test: Task 3, `test_decisions_persist_and_rebuild_is_deterministic`.
4. **Caption corrections made on the original asset.** They must carry over to the clean voice at remapped
   times. Test: Task 3, `test_corrections_follow_the_clean_voice`.
5. **Denoise binary missing or failing.** The user expects a clean voice without AI denoise plus a clear warning,
   never a crash or a silent pass-through labelled "denoised". Test: Task 1,
   `test_denoise_missing_binary_warns`.

---

### Task 1: Noise measurement + DeepFilterNet denoise

**Files:**
- Create: `scripts/rawcut/voice/__init__.py`, `scripts/rawcut/voice/noise.py`
- Modify: `setup.sh` (`--denoise`: ask, download the release asset, chmod), `.gitignore` (`vendor/`),
  `scripts/rawcut/tools.py` (capability `deepfilternet`), `assets/LICENSES.md`
- Test: `tests/test_voice.py`

**Interfaces:**
- Produces:
  - `measure_noise(path: Path) -> {"floor_db", "speech_db", "snr_db", "noisy": bool}`
  - `deepfilter_path() -> Path | None`
  - `denoise(src: Path, dst: Path, mode: str = "auto") -> {"applied": bool, "engine": "deepfilternet"|None,
    "reason": str, "noise": {...}, "warning": str|None}`. Always writes `dst`: a 48 kHz mono WAV, a copy when
    denoise is not applied.

- [ ] **Step 1: Write the failing tests**
  - `test_measure_noise_clean_vs_noisy`: a sine-plus-silence fixture gives `noisy is False`; the same fixture
    plus pink noise at −35 dBFS gives `noisy is True`.
  - `test_denoise_auto_skips_clean`: `applied is False` and `dst` exists.
  - `test_denoise_missing_binary_warns`: monkeypatch `deepfilter_path` to return None, use `mode="on"`. Expect
    `applied False`, `warning` contains "setup.sh --denoise", and `dst` exists.
  - `test_denoise_reduces_noise` (skip if no binary): noisy speech (`say` + pink noise) has a floor at least
    10 dB lower after denoise.
- [ ] **Step 2: Run** `bin/rawcut-test tests/test_voice.py`. Expected: FAIL (import).
- [ ] **Step 3: Implement.** `deep-filter` CLI: `deep-filter <in.wav> -o <outdir>`. The input must be 48 kHz;
  convert with ffmpeg first. After asking the user, download the binary with
  `curl -L https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6-aarch64-apple-darwin`.
- [ ] **Step 4: Run the tests.** Expected: PASS. Then commit.

### Task 2: Cut planning (pauses, fillers, repeats)

**Files:** Create `scripts/rawcut/voice/cuts.py`; test in `tests/test_voice.py`.

**Interfaces:**
- Consumes: `explainer.words.Word` (`roman`, `norm`, `start`, `end`).
- Produces:
  - `@dataclass Cut: id: int, kind: "pause"|"filler"|"repeat", start: float, end: float, status:
    "auto"|"pending"|"approved"|"rejected"|"restored", note: str`
  - `plan_cuts(words: list[Word], duration: float) -> list[Cut]`, sorted, ids 1..n by start. Pause and filler
    cuts are `auto`; repeat cuts are `pending`.
  - `active(cuts) -> list[tuple[float, float]]`: the merged ranges actually removed (`auto` + `approved`).
- Rules:
  - A pause cut removes `[a.end + 0.125, b.start - 0.125]` when `b.start - a.end > 0.6`.
  - A filler cut removes `[w.start, w.end]`, widened into adjacent gaps by ≤ 0.1 s.
  - A repeat cut covers the first attempt: `[words[i].start, words[j].start)`, where words `i..i+k-1` equal words
    `j..j+k-1` (k ≥ 3, j ≥ i+k, `words[j].start - words[i].start ≤ 8.0`). Take the longest match; don't overlap
    other repeats.
- [ ] **Step 1: Failing tests** with synthetic `Word` lists:
  - `test_long_pause_shortened_to_quarter_second`: a 1.2 s gap gives one pause cut of 0.95 s.
  - `test_filler_cut_but_matlab_kept`
  - `test_repeats_are_pending_not_cut`: "race condition tab hota hai, race condition tab hota hai" gives one
    `repeat`, `pending`; `active()` excludes it until its status is `approved`.
  - `test_cuts_merge_and_never_split_kept_words`: no active range intersects a kept word's `[start, end]`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS. Then commit.

### Task 3: Build the clean voice (render, remap, ingest, decisions)

**Files:** Create `scripts/rawcut/voice/edit.py`; modify `scripts/rawcut/cli.py` (command `voice`); test in
`tests/test_voice.py`.

**Interfaces:**
- Consumes: Task 1 `denoise`, Task 2 `plan_cuts`/`active`, `explainer.words.word_list`/`_raw_words`,
  `transcribe.load_transcript`, `ingest.ingest`.
- Produces:
  - `build_clean_voice(ws, project, asset_id, *, denoise="auto", approve=(), reject=(), restore=()) ->
    {"asset": rel_path, "asset_id": str, "cuts": [Cut as dict], "pending": [ids], "removed_s": float,
    "duration_s": float, "denoise": {...}}`
  - `remap(t: float, removed: list[tuple[float, float]]) -> float | None`: None when `t` falls inside a removed
    range.
- Decisions live in `.studio/projects/P/voice/<asset_id>.json` as `{id_key: status}`, where `id_key` is
  `f"{kind}@{start:.2f}"`. Keys are stable across re-runs.
- Derived file: `03_MISC_ASSETS/<P>/voice/<stem>_clean_<sha8>.wav`. `sha8` hashes (source sha256, active ranges,
  denoise applied). An existing file is reused.
- Transcript for the derived asset: the source transcript with words outside removed ranges remapped. Segment
  times are recomputed from their words. Written as `<derived_id>.<model>.json` with `"derived_from"`.
- Corrections: the source asset's `word_fixes` entries are copied to the derived asset with remapped `at`.
- Audio: ffmpeg `atrim` each kept segment, then `acrossfade=d=0.015` between consecutive segments; 48 kHz mono
  WAV.
- CLI `rawcut voice -p P [--asset A] [--denoise auto|on|off] [--approve N]… [--reject N]… [--restore N]…`
  prints:
  - the cut table (`#, kind, start-end, status, note`)
  - the pending repeat questions with both texts
  - the removed seconds and the denoise decision
- [ ] **Step 1: Failing tests:**
  - `test_clean_voice_word_timing_within_one_frame`: placed `say` words with a 1.5 s gap, an "um" and a repeated
    phrase, plus a hand transcript. After approving the repeat, measure each kept word's onset in the derived
    audio and assert |remapped start − onset| ≤ 33 ms (use `sync.onsets`).
  - `test_no_clicks_at_cuts`: the max abs sample delta within ±2 ms of each joint is < 0.2.
  - `test_decisions_persist_and_rebuild_is_deterministic`
  - `test_corrections_follow_the_clean_voice`
  - `test_original_untouched`: the source sha256 is unchanged.
  - `test_voice_cli_lists_pending_repeat`
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS. Run the full suite. Then commit.

### Task 4: Workflow + docs + status
- Modify:
  - `workflows/explainer.md`: step 2 becomes `$R voice -p P` after transcription, asking the user about pending
    repeats, and the plan uses the clean voice asset.
  - `SKILL.md`: a routing line for "noise / pauses / retakes in a voiceover".
  - `BUILD_STATUS.md`, `CHANGELOG.md` (0.3.0)
- [ ] Verify `bin/rawcut doctor` lists deepfilternet; run the full suite; commit.
