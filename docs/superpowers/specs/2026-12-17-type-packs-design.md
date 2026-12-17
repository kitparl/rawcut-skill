# Type packs: trendy, content-matched typography for explainers

## Intent
The user finds explainer text outdated and lifeless ("not trendy/viral, not interactive"). Today the explainer engine
uses only Inter / Space Grotesk / JetBrains Mono (+ Mukta for Hindi), titles appear statically, and karaoke captions only
fade a word from grey to white. Goal: text that looks like what performs on Instagram Reels right now, chosen to fit the
content of each video, and moves per word.

## Goals
- 4 curated **type packs** (font pairing + caption animation + keyword-highlight style + title entrance), chosen per video.
- Automatic choice from content (topic, tone, brief); explicit override in the plan.
- Word-level motion in captions: pop/slam/pill per spoken word, accent on keywords.
- Hindi/Devanagari looks as good as English in every pack.

## Non-goals
- New colour themes (mono-dot / neon-hud stay; packs are orthogonal to colour).
- Emoji/sticker overlays, sound-synced shake on every element (maybe later).
- Restyling every scene component; only text-heavy ones (TitleCard, Text, Captions, EndCard, Counter) adopt pack fonts.

## Anti-goals
- Any network font loading at render time (fonts stay local, a missing font still fails the render).
- Motion that hurts readability: a caption word must be fully legible ≥ 4 frames before the next word starts.

## Approaches
- **A. Style packs with auto-select (chosen by user).** Curated, consistent, QC-able; medium effort.
- B. Swap fonts + one pop animation. Cheap, but every video looks the same; doesn't meet "based on content".
- C. AI-generated freeform styling per video. Max variety, inconsistent, hard to QC.

## Design
**Packs** (`remotion/src/typepacks.ts`, mirrored in `explainer/typepacks.py` for QC/selection):

| pack | display / body | Devanagari | captions | keyword | title entrance | fits |
|---|---|---|---|---|---|---|
| `bold-viral` | Montserrat Black, UPPERCASE | Poppins Bold | 1–3 words at a time, pop-in scale 0.6→1.08→1 | yellow/green box behind word | words slam in, staggered | motivation, money, facts, hooks |
| `clean-creator` | Poppins SemiBold | Poppins SemiBold | full line, rounded pill slides behind spoken word | accent-coloured word | slide-up + blur-in | tutorials, tech, how-to |
| `editorial` | Inter Tight + Instrument Serif Italic for emphasis | Tiro Devanagari Hindi / Mukta | soft fade-up per word | keyword switches to serif italic | letter-spaced fade | storytelling, aesthetic, history |
| `hype` | Anton / Bebas Neue condensed | Baloo 2 ExtraBold | single word, slam (scale 1.4→1) + 2-frame shake | red/accent fill + stroke | slam + flash | news, shocking facts, sports |

**Selection.** Plan field `explainer.type_pack` (enum above, optional). If absent: `series.type_pack` from brand.yaml,
else a compile-time heuristic over title/scene text (keyword lists per tone) falling back to `clean-creator`. SKILL.md
gets a short table telling the planning agent which pack fits which content so it normally sets the field itself.

**Keywords.** Optional `explainer.captions.emphasis: [words]`; when absent, auto-pick numbers, money/percent tokens,
and words that also appear in a TitleCard. Max ~1 emphasised word per cue.

**Fonts.** Download OFL fonts once into `assets/fonts/` (Montserrat, Poppins, Inter Tight, Anton already present,
Bebas Neue, Baloo 2, Tiro Devanagari Hindi), add to LICENSES.md, `setup.sh --remotion` copies them, `fonts.ts` loads
only the active pack's faces. `qc.py` FONT_FILES becomes per pack; X05 glyph check runs against the pack's fonts.

**Components.** `stack()` takes the pack into account; Captions, TitleCard, Text, EndCard, Counter read
`pack.captionAnim` / `pack.titleAnim`. Gallery gets one strip per pack for visual review.

## Left to the builder
Exact easing curves, per-pack size multipliers (condensed fonts need ~1.15× size), keyword lists for the heuristic.
