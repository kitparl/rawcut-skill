# Platform delivery & handoff

Profiles (`config/export_profiles.yaml`): vertical 1080×1920 · landscape 1920×1080 · square 1080×1080 ·
portrait 1080×1350 · vertical_4k · landscape_4k. Delivery codec: H.264 High, yuv420p, BT.709 tags, AAC 320k
48 kHz stereo, `+faststart`. Safe areas per platform are configurable and marked `verified: false` — confirm
current platform guidance for client work instead of treating them as permanent facts.

```bash
$R deliver -p P --version N [--graphics-layer] [--no-editable] [--force]
```
Requires `technical_pass` (or `--force` with a reason you state to the user). Produces:
- `Final/vNNN/P_vNNN_<ratio>.mp4` (never overwritten; identical content is a no-op)
- The same `Final/vNNN/` folder includes `License_Report.json`, `Credits.txt` (required credits first) and
  `Asset_Sources.csv`. Check unknowns and third-party restrictions before publication.
- `Captions/P_vNNN_<lang>.srt|.vtt` — accessible captions (not shortened on-screen text)
- `Editable_Project/` — canonical `timeline_vNNN.json`, `plan_vNNN.yaml`, `.otio` (re-read & verified),
  CMX3600 `.edl` (V1 cuts), optional `*_graphics_alpha.mov` (ProRes 4444 with alpha: drop on the top track of
  any NLE), `README_interop.md` stating what is and isn't verified
- `Reports/delivery_manifest_vNNN.json` (files + sha256, render params, flags)

Interoperability honesty: no NLE is installed here, so OTIO/EDL import is **unverified**; Resolve's scripting
API needs Resolve Studio running. Never call a JSON file a native project. Grades, reframes and ducking are
baked or recorded as metadata only.

Alternate versions: copy the plan, change `output.profile`, re-check `focus`/`fit` per clip and text positions,
build a new version. Cut-downs: new plan per duration with its own hook.
Publishing pack (if asked): titles, cover frame (`$R review` overview helps choose), caption/description,
keywords/hashtags, CTA — grounded in the content, no invented metrics.
