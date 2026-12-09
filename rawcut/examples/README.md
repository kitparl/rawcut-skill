# Examples (all built and rendered during development)

| File | What it shows |
|---|---|
| `demo_reel_plan.yaml` | footage reel: auto-reframe, punch-in, J-cut, dissolve / smooth_left / dip_to_black, blur_fill, rotated phone clip, VFR source, rounded PiP, title/lower third/stat/end card/progress bar anchored to clips, transcript captions, ducked music + beat sync, SFX anchored to a cut |
| `hindi_typography_plan.yaml` | no-footage typography film: Hindi/English kinetic text, quote, counter with Devanagari suffix, bar chart, logo wipe, end card, gradient scenes |
| `review_example.yaml` | a recorded creative review (scores need evidence) |

Try them on the synthetic fixtures:
```bash
bin/rawcut new-project Demo_Reel && bin/rawcut fixtures -p Demo_Reel
bin/rawcut ingest -p Demo_Reel && bin/rawcut analyze -p Demo_Reel --transcribe
cp examples/demo_reel_plan.yaml "$RAWCUT_WORKSPACE/.studio/projects/Demo_Reel/plans/draft.yaml"
bin/rawcut build -p Demo_Reel --plan .studio/projects/Demo_Reel/plans/draft.yaml
bin/rawcut render -p Demo_Reel --preview && bin/rawcut review -p Demo_Reel
```
