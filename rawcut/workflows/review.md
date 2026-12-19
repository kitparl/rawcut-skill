# Review — a separate pass that judges the actual render

Use [Studio](dashboard.md) through `preview P` for review, comparison and annotation. Choose the exact render and inspect its QC tab. Keep the CLI checks and independent creative review below.

```bash
$R review -p P [--version N]              # technical QC on the latest render + review packet images
$R review -p P --version N --record review.yaml
```

Use `$R review -p P --version N --serve` to [review in a browser](studio.md#comment-on-a-render).
Check G07 sparse ranges and L-… approved rule warnings against the intended edit. Both are advisory.

## 1. Technical QC (measured; blocks delivery on critical/major fails)
T01 file · T02 size · T03 fps · T04 duration · T05 codecs · T06 audio format · T07 BT.709 tags · T08 full decode ·
T09 unintended black (dips/dark cards excluded) · T10 frozen footage (source-static excluded) · T11 integrated
loudness · T12 true peak · T13 sample clipping · T14 unexpected silence · T15 A/V length · G01 missing glyphs ·
G02 safe area · G03 text size · G04 hold times · G05 component warnings · G06 colliding text · C01 caption reading
speed · D01 max duration. Each fail has measured vs expected values.

## 2. Look (mandatory)
Open `Reports/review_vNNN/overview.jpg`, `events.jpg` (mid-transition, entering/at-rest typography, caption
frames) and `waveform.png`. Switch mindset: you are the client's toughest editor, not the author. Check: does the
first frame stop a scroll with sound off? Is every text readable at phone size, kerned, not covering faces or
product? Do transitions feel motivated? Is the pacing alive in the middle? Does the ending pay off? Any
continuity jumps, color mismatches, awkward crops, stray black frames?
If something matters that stills cannot show (motion smoothness, lip sync, music phrasing), say it was not
verifiable from frames.

## 3. Record (judgment, with evidence)
```yaml
reviewer: claude (separate review pass)
scores:            # 0-5, each with evidence: timestamp + observation
  hook: {score: 4, evidence: "00:00-00:01.5 tactile close-up; title lands at 0.4 s"}
  pacing: {score: 3, evidence: "00:08-00:14 three similar shots; energy dips"}
  # narrative_clarity, clip_selection, visual_continuity, typography, motion_quality, sound, color,
  # reference_alignment, brand_fit, originality, accessibility, overall_polish
critical_failures: []          # anything that must block approval
issues:
  - {id: R1, range: "00:08.0-00:14.0", severity: major, evidence: "...", cause: "...", fix: "cut 2 of 3 shots", stages: [EDIT_PLAN]}
verdict: revise                # pass | revise
```
Creative pass = mean ≥ 3.5, no critical failures, no open major issues. Scores are labelled judgment, never
measurements. Don't inflate; don't score what you couldn't observe (leave it out).

## 4. Loop
`verdict: revise` → `workflows/revise.md` with the smallest fix per issue. Stop after 3 automatic rounds
and report what remains and why.
