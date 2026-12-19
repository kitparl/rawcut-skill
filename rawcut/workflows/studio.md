# Review, learning and production tools

Open [Rawcut Studio](dashboard.md) with `preview` for the full workspace, live render discovery and revision briefs. The single-render server below remains available.

Run these commands inside the skill directory. Replace `P`, version numbers and asset names with the project’s own values. `bin/rawcut doctor` checks the local models and whether optional services have keys. It makes no generation requests.

## Local setup

```sh
./setup.sh
./setup.sh --remotion
./setup.sh --denoise
./setup.sh --vision
bin/rawcut doctor
```

The optional denoiser is DeepFilterNet 0.5.6. The vision installer downloads about 162 MB and verifies SHA-256 checksums for [OpenCV Zoo PPHumanSeg](https://github.com/opencv/opencv_zoo/tree/main/models/human_segmentation_pphumanseg) and [CLIP ViT-B/32](https://huggingface.co/Xenova/clip-vit-base-patch32). Models live under the ignored `vendor/` folder. All three run locally.

## Comment on a render

```sh
bin/rawcut review -p P --version 3 --serve
bin/rawcut context -p P
```

Open the printed loopback link on the same machine. The server uses the latest render of the selected version. Add `--render 04_OUTPUT/P/Drafts/FILE.mp4` to choose a different registered render. Click the rail under the player or press C to pin a moment, type a note and save. Select a note or marker to seek back. Notes persist in `.studio/knowledge/feedback.jsonl` with project, version, file, seconds and candidate ID. Ctrl+C stops the server. Run normal `review` separately for QC.

## Turn feedback into rules

```sh
bin/rawcut intake -p P --user studio-owner
bin/rawcut learn feedback --project P --version 3 --text "Hold titles 2s"
bin/rawcut learn list --status candidate
bin/rawcut learn show RULE_ID
bin/rawcut learn edit RULE_ID --rule "Keep titles readable for two seconds" --check min_title_s=2
bin/rawcut learn promote RULE_ID --reason "Confirmed for this series"
bin/rawcut learn retrieve --project P
```

A stable user profile can also come from the top-level `user` field of project.yaml or .studio/config/studio.yaml. A proposal begins in the current project scope. Identical proposals in that scope accumulate evidence. Review the suggestion against the original words before promoting. To make a confirmed preference portable, use `learn edit RULE_ID --scope-user studio-owner --scope-brand Aurum`. Scope flags replace the whole scope. Omit them to retain it.

List the IDs actually used under `knowledge_applied` in the plan. Each approved, applicable rule gets one application per version. `approve` and `revise` automatically score the referenced version. A changed verdict replaces its earlier score. The acceptance rate helps rank equally scoped rules. Comments never approve a version. Review statistics reflect correlation with an edit, since a revision may concern something else.

QC runs applicable approved checks, including rules the plan failed to cite. `L-…` entries warn on violations and skip missing measurements. Updating rule text also updates its inferred check. Supply `--check` to set an explicit bound. The supported phrases are deliberately narrow.

| Metric | Example feedback | Measurement |
|---|---|---|
| min_text_px | Text at least 48px | Smallest reported graphics text or estimated primary explainer text, in full-resolution pixels |
| min_title_s | Hold titles 2s | Shortest title or title card |
| max_shot_s | Shots at most 4s | Longest V1 clip or explainer scene |
| max_duration_s | Max duration 60s | Timeline duration |
| max_music_db | Music gain at most -14dB | Highest music clip gain before mixing |
| min_fill_pct | Frame fill at least 8% | 10th percentile of visible detail across sampled frames |
| max_caption_cps | Captions at most 20 cps | Fastest cue in non-space characters per second |

G07 downsamples the rendered video and measures the fraction of a 16×16 grid with visible contrast. It samples up to four frames per second, capped at about 3,600 samples. For explainers it also checks the centre at half the threshold so headings and captions alone cannot hide a gap. A scene title takes the central position until the first visual if the opening beat lasts at least 0.75 seconds. Inspect reported spans of at least 0.75 seconds. A plain backdrop or intentional pause may be valid. Adjust `review.min_detail_pct` in workspace config if needed. This heuristic cannot tell whether a detailed frame has a meaningful subject.

## Footage and audio

```sh
bin/rawcut stock search "street traffic after rain" -p P --source local
bin/rawcut stock search "Delhi traffic" -p P --source pexels --orientation any
bin/rawcut stock fetch 12345 -p P --source pexels
bin/rawcut sound library
bin/rawcut sound library carefree miss
bin/rawcut voice -p P --denoise auto
```

Local search compares the query to actual image embeddings. It samples up to 24 frames per clip, roughly one every three seconds for shorter videos. It includes the project's footage and shared stock, excludes reference collections, and caches local previews and embeddings by content hash. Use the returned path and time to select an excerpt. Inspect nearby frames for motion and context. For stills use `--type image`.

Pixabay remains the default remote provider. [Pexels](https://www.pexels.com/api/documentation/) uses `PEXELS_API_KEY`. Remote searches send the query and filters. Keep searches free of private details. Preserve provider and creator credits, check releases and review the [Pexels license](https://www.pexels.com/license/) before publishing.

The sound library lists three recordings and seven effects. Selecting names copies files and provenance into the shared Music and SFX directories. Use the returned paths in the plan. For explainers, set `sound: {library: licensed}` to use licensed music and selected UI effects automatically. Other cues use the synth. Check the mix against the voice. Include required credits from the delivery folder when publishing. See [audio sources](../assets/LICENSES.md).

## Speaker cutouts and tracking

```sh
bin/rawcut vfx track -p P --asset shot.mp4 --box 120 80 170 190
bin/rawcut vfx cutout -p P --asset interview.mp4
bin/rawcut vfx behind -p P --asset interview.mp4 --text "TWO TAKES" --y 0.3
```

Use an SDR video with even dimensions. Outputs go to `03_MISC_ASSETS/P/VFX`. The tracker takes first-frame pixel coordinates in x, y, width, height order. Include texture around the object. It writes a marked video plus per-frame boxes and scores in JSON. Null boxes indicate lost tracking. The fixed-size template works best for short moves with little change in scale or appearance.

The cutout is a ProRes 4444 video with transparency. Place it in `overlays` with `fit: fill` or `fit: fit`, no rounded corners. Use `audio: own` if the overlay should supply dialogue. The behind effect makes an MP4 with a single title, positioned by fractional frame height. Both segment people, including bystanders. Check hair, hands, fast motion and cuts. For long recordings the output can be large. The original media and source rights are preserved.

## Post performance

```sh
bin/rawcut analytics record -p P --version 3 --platform youtube --id VIDEO_ID --views 4200 --likes 182
bin/rawcut analytics pull -p P --version 3 --platform youtube --id VIDEO_ID
bin/rawcut analytics pull -p P --version 3 --platform instagram --id 123456789
bin/rawcut analytics report -p P
```

Use the actual published ID and corresponding edit version. Manual counts work offline. Pull uses `YOUTUBE_API_KEY` for [YouTube statistics](https://developers.google.com/youtube/v3/docs/videos/list) or `INSTAGRAM_ACCESS_TOKEN` for [Instagram professional media insights](https://developers.facebook.com/docs/insights/references/) with Instagram Login. These commands read metrics only. Run again to refresh. No publishing or automatic polling occurs.

The report and future context compare median views by platform, theme or type system, and cited rule within the same user, brand and client. Only the latest snapshot for each post contributes. Compare posts of similar age and reach. Performance can suggest an experiment. It never approves edits or promotes rules.

## Optional generation

See [image generation and budget controls](../adapters/generation/README.md). No normal build, review or search triggers paid inference.
