# Generation adapters (not configured)
No image/video/voice generation service is configured or called. To add one:
1. The user explicitly authorizes the provider, cost ceiling and what may be uploaded (`permissions` in intake).
2. Key via environment variable only (never in files/logs).
3. Implement `generate(shot_spec) -> file` that records provider, model/version, prompt/params, cost and
   provenance next to the output; mark generated media as synthetic in plans and deliverables.
4. Inspect outputs (artifacts, text errors, continuity) before compositing.
Local placeholder voice: `studio.py tts` (macOS `say`) — disclosed as synthetic. No voice/likeness cloning
without the person's permission.
