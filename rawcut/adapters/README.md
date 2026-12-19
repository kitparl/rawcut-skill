# Adapters — capability registry

`studio.py doctor` probes every adapter and reports: available, version, features, local/cloud, limitations,
and `tested` (evidence from the last `bin/rawcut-test` run). Status as built:

| Adapter | Status | Notes |
|---|---|---|
| ffmpeg / ffprobe (`adapters/ffmpeg`) | **verified** (baseline) | all cutting, filters, mixing, encoding; ffmpeg-full recommended |
| Python motion engine (Pillow + raqm) | **verified** | typography/motion graphics, Devanagari shaping |
| faster-whisper | **verified** | local ASR; isolated worker process |
| OpenCV (Haar faces) | **verified** | reframing; pin `opencv-python-headless<5` |
| OpenTimelineIO / CMX3600 EDL | **written + self-verified** | NLE import not verified (no NLE here) |
| macOS `say` | **verified** | placeholder VO only, disclosed |
| Remotion (`adapters/remotion`) | optional, not installed | see README there |
| Blender (`adapters/blender`) | optional, not installed | see README there |
| DaVinci Resolve API (`adapters/resolve`) | blocked | needs Resolve Studio running; use OTIO |
| [fal image generation](generation/README.md) | opt-in, simulated API tests | Requires permission, budget, key and explicit execution |
| [Vision and media](../workflows/studio.md) | optional | CLIP, PPHumanSeg, DeepFilterNet, Pexels, Pixabay |
| [Post analytics](../workflows/studio.md#post-performance) | manual or read-only APIs | YouTube and Instagram |

Adding an adapter: implement a probe in `scripts/rawcut/tools.py::capability_report`, a module that consumes
the canonical timeline (never a new timeline format), a test in `tests/`, and document degraded modes here.
