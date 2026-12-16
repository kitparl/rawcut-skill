# Remotion adapter (installed: faceless explainer engine)

Status: **implemented and tested** (`tests/test_explainer_render.py`, marker `remotion`).
Pinned: remotion / @remotion/cli / @remotion/renderer 4.0.550, React 19.3.1 (`remotion/package-lock.json`).

Install: `setup.sh --remotion` (asks first; needs Node 20+; downloads ~200 MB headless Chrome and copies
`assets/fonts` into `remotion/public/fonts`).

License: Remotion is free for individuals and companies of up to 3 people. The current user is an individual.
A larger organization must buy a Remotion company license before using this adapter.

How it is used: plans with an `explainer:` section compile to one V1 clip of type `explainer`; the renderer calls
`rawcut.explainer.remotion.render_video()` (`npx remotion render src/index.ts Explainer …`) and caches the
segment by props hash. Audio, loudness, QC, review and delivery stay in rawcut.
Scrub a version: `rawcut studio-preview -p P`.
