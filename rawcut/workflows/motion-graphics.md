# Motion graphics & typography-only films (GENERATIVE mode)

> Faceless tech explainers (UI mocks, diagrams, dot icons, voice-synced karaoke) use the Remotion engine:
> see `workflows/explainer.md`. This page covers the built-in Pillow engine.

When there is no footage (or text carries the story), build the film from type, shape, color and sound.

1. **Script → beats.** Write or tighten the script. One idea per beat; 3–7 words on screen at a time for
   short-form. Mark emphasis words. Estimate reading time (≈3.2 words/s + 0.5 s).
2. **Style system.** Pick a type system (`$R presets`) and override brand colors/fonts. Decide one motion
   language (e.g. editorial line-rise + slow dissolves; or bold pop-ins on the beat) and keep it.
3. **Scenes.** Each scene = a `color` card in `video:` (solid/gradient, optional `punch_in` drift) with an `id`,
   plus components anchored to it (`at: "@s2+0.2"`, `end: "@s2.end"`).
4. **Components.** `kinetic` (swap/stack/words modes) for lines, `quote`, `stat` counters, `bar_chart`,
   `callout`, `logo` reveal, `end_card`; `shape` for rules/accents. Vary composition by content — don't put
   every line dead-center.
5. **Sync.** With music: align scene changes to bars (`beat_sync` applies to cut points; anchor text to scenes).
   With VO: use `captions` + `kinetic` `mode: words` with `words_at` from transcript timings.
   No music/VO available → intentional silence (`audio: {silent: true}`) or a licensed track; never invent a
   TTS service. Local narration: `$R tts -p P --text "..."` ([voices](studio.md#narration-and-dubbing), disclose as synthetic).
6. **Iterate fast.** `$R motion-preview --component title --props '{"text":"…"}' --type-system luxury` renders
   frames of one component in seconds — check typography before a full render.
7. **Render & inspect** at standard+ quality; QC checks glyph coverage (no tofu), safe areas, text size,
   hold times and text-on-text collisions. Look at the events sheet: entering + at-rest frames per component.

Numbers in stats/charts must be real or labelled illustrative. Procedural animation is never described as
AI-generated or photographic footage.

**Optional adapters** (not required, see `adapters/`): Remotion (React motion; license terms apply), Blender
(3D titles). The built-in engine is the tested path.
