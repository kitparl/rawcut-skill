# Review, learning and production tools

Open [Rawcut Studio](dashboard.md) with `preview` for the full workspace, live render discovery and revision briefs. The single-render server below remains available.

Run these commands inside the skill directory. Replace `P`, version numbers and asset names with the project’s own values. `bin/rawcut doctor` checks the local models and whether optional services have keys. It makes no generation requests.

## Local setup

```sh
./setup.sh
./setup.sh --remotion
./setup.sh --denoise
./setup.sh --vision
./setup.sh --voice
./setup.sh --upscale
./setup.sh --images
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

## Multicam

```sh
bin/rawcut multicam -p P --cam A.mp4 --cam B.mp4
bin/rawcut multicam -p P --cam host.mp4 --cam guest.mp4 --cam room.mp4 --wide 3 --audio recorder.wav --profile landscape
bin/rawcut build -p P --plan .studio/projects/P/plans/multicam.yaml
```

Cameras are aligned by their sound, including the slow clock drift between devices. Recordings without shared sound are refused. The result is a normal plan in `plans/multicam.yaml`, and each run replaces that file, so copy it before hand editing. Read the reported offsets and `error_ms`, then check lip sync in the preview.

`--switch auto` follows the active speaker when each person is clearly louder on their own camera's microphone. Otherwise it alternates around the first camera and cuts in pauses. Speaker mode without `--audio` uses each camera's own sound. Every other case uses one continuous track, the recorder or the first camera. Switching reads microphone levels only, so review reactions, overlapping speech and anyone off microphone. `--wide N` breaks up turns longer than `--max-shot`.

## Narration and dubbing

```sh
./setup.sh --voice
bin/rawcut tts -p P --text "आज हम race condition समझेंगे।" --voice hm_omega
bin/rawcut tts -p P --file 01_RAW_CLIPS/P/script.txt --speed 1.05
bin/rawcut dub -p P --srt 04_OUTPUT/P/Captions/P_en_translation.srt --voice am_michael
```

[Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) runs locally. Hindi voices are hf_alpha, hf_beta, hm_omega and hm_psi. Write Hindi words in Devanagari. English terms inside the sentence may stay in Latin script. Its authors grade the Hindi voices C, so prefer the creator's own voice and ask them to audition the result. Numbers and names need a listen. All output is synthetic and must be disclosed. There is no voice cloning.

For a dub, translate the captions yourself with the original timings, then run `dub`. Fragments of one sentence are joined, long lines are sped up by at most 1.3x, and lines never overlap. Shorten the translations it reports as late and run it again. In the plan set the original clips to `audio: mute` and add the track under `audio.voiceover`. Lips will not match.

## Local images and upscaling

```sh
./setup.sh --images
./setup.sh --upscale
bin/rawcut image -p P --prompt "Steel bowl of fresh pasta, warm window light" --size vertical --seed 7
bin/rawcut upscale -p P --asset old_photo.jpg --scale 2
bin/rawcut upscale -p P --asset clip.mp4 --scale 2 --in 3 --out 8
```

Images use FLUX.2 klein 4B on Apple Silicon, offline and free. On an M1 Pro with 16 GB a 768×1344 picture took 52 to 75 seconds. Change the seed for a variation. Look at every image before using it: hands, text, logos and recognizable people. Never present one as documentary evidence. Disclose it where the platform asks.

Upscaling uses Real-ESRGAN and reaches 3840 pixels on the long edge. It invents plausible detail, so avoid it for evidence, documents and small faces. Each video frame is processed separately. Check for flicker. Clips are limited to 30 seconds unless `--max-seconds` is raised.

## Record a product demo

```sh
bin/rawcut capture -p P --url http://localhost:3000 --steps .studio/projects/P/demo.yaml --own
```

```yaml
- wait: 1
- type: {into: "#email", text: "demo@example.com"}
- click: "Sign up"                  # visible text or a CSS selector
- zoom: {to: "#result", scale: 1.8}
- zoom: {duration: 0.6}             # back to the full page
- scroll: {to: "#pricing", duration: 1.5}
```

Views are phone (1080×1920), desktop (1920×1080) and desktop-vertical (1080×1920). The recorder opens a fresh browser without the user's logins, denies downloads and stores the address without its query. Only click and type what the user asked for, since actions on a live site are real. Never put passwords or personal data in steps. CSS animation is slowed to match the recording. Script-driven animation and video can look too fast. `--own` clears the clip for commercial use and is only for pages that belong to the user. Otherwise rights stay unknown until checked.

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
