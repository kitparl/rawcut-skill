# Faceless explainer engine (Remotion) — design

Date: 2026-12-16 · Status: draft for approval · Project 1 of 4

## Intent and why
The user is a solo creator making premium Instagram Reels and YouTube Shorts in Hinglish, mostly about tech
(system design, engineering, careers). They want rawcut to replace a human editor: every decision stays under
their control, timing included, through chat with Claude.

Their stated priority order:
1. **Faceless animated explainers** (this project)
2. Talking-head reels with B-roll and diagrams cut in, plus a browser timeline page for drag-to-adjust control
3. Premium VFX (subject cutout, tracking, speed ramps, glow/grain, looks)
4. Motion polish and sound design (SFX library, whooshes)

AI character animation comes later, through paid generation services.

The user gave three accounts as the style target. Their reels are in
`Video_Editing_Workspace/02_REFERENCE_VIDEOS/Global_Style_References/`. The measured profile and recorded
observations are in the `Style_Study` project
(`.studio/projects/Style_Study/style_profile.json`, `04_OUTPUT/Style_Study/Reports/style_obs.yaml`).

What makes the references premium (seen in frames, not inferred from metadata):
- **engineeringdigest:** pure black canvas, a small scene title at the top, and one idea per scene. Icons are
  dot-matrix or ASCII line art (router, laptop, globe, firewall). The screens are realistic app/UI mocks:
  Wi-Fi list, login form, browser window, earnings chart, news cards, and a dot-matrix world map with highlights.
- **sys_design_101:** a persistent series frame (header bar with series name and episode number). Neon-green
  glowing cards and node diagrams build up step by step. Problem states are red and solution states green.
  The reels also use code cards, huge bold title cards ("RACE CONDITION") and a word-by-word karaoke caption at
  the bottom (spoken word white, upcoming words grey). Text is Hinglish with Devanagari words.
- **dreadseconds:** AI-generated 3D characters. Out of scope here.
- **Measured:** about −14 LUFS integrated. 7 of 12 reels have no hard cuts: scenes change by elements
  animating in and out on one continuous canvas, so cut-rate metrics don't describe this style.

The current Pillow motion engine cannot reach this look (glow, blur, rounded UI cards, dense iconography).
The user chose **Remotion**. They are a single individual, so the Remotion license is free for them.

## Goals
- From the user's recorded voiceover (VO) plus a short brief, produce a 30–120 s 9:16 faceless explainer whose
  visual quality the user judges comparable to the references, side by side.
- **Speech-synced animation.** Every element can enter, change or exit on a spoken word, taken from the
  word-level transcript, so diagrams build exactly as the user says the words.
- **A component kit** covering the reference vocabulary:
  - series frame
  - scene title
  - giant title card
  - karaoke captions (Hinglish and Devanagari)
  - node/arrow diagrams with flowing "data packets"
  - code card
  - UI mocks: phone, browser window, chat bubble, notification, form, list, social/news card, terminal
  - dot-matrix icons
  - dot-matrix world map with region highlights
  - counters, bar and line charts
  - problem/solution color states
  - end/follow card
- **At least two original themes**, inspired by the references but not copies:
  - `mono-dot`: black canvas, white/blue, dot icons
  - `neon-hud`: dark green with neon glow
  
  Each theme has the user's own series name, handle and colors.
- **Chat-first control.** Claude writes and edits a scene script. The user asks for changes in words, e.g.
  "make the DB appear when I say 'database'" or "slower", and each change is a new immutable version, as today.
- **A scrubbable preview.** Remotion Studio can be opened on the current version so the user can scrub the
  animation without a full render. This is a stopgap until the project 2 timeline page.
- **Reuse rawcut for everything around the picture:** projects, versions, VO cleanup and loudness (−14 LUFS
  target), optional licensed music with ducking, QC, review packets, delivery (MP4 + SRT) and learning.

## Non-goals (this project)
- Talking-head editing, B-roll search, the browser timeline page (project 2)
- Subject cutout, tracking, speed ramps (project 3)
- A sound-effects library (project 4). Basic music ducking already exists.
- 3D-rendered scenes (the toll plaza in sys_design_101 #4) and AI-generated characters
- Voice cloning or AI voice as the final narration. The local `say` placeholder may be used only to time a
  draft, and it is disclosed.

## Anti-goals
These would make the project a failure even if it technically works.
- Copying a reference's branding, series name ("ALGO REELS"), watermark, exact layouts or assets.
- Visuals that drift out of sync with speech. Sync error above ~2 frames on a keyed word is a defect.
- Fake "real" data. Mock screens of real companies (earnings, headcounts, news) must use real, sourced numbers
  or be labelled illustrative. No fabricated quotes attributed to real people.
- Third-party brand logos (Gmail, GitHub, SAP…) used without the user knowingly opting in. Default to generic
  icons and name the brand in text.
- A workflow that needs the user to write code or JSON by hand.
- Non-determinism: the same version must render identically.

## Constraints
- **Machine:** macOS, M1 Pro, 16 GB. Node v22.15 (nvm) is installed. Python 3.12 venv. ffmpeg is Homebrew
  `ffmpeg-full` (keg-only, used via rawcut's wrappers).
- **Install:** Remotion and its headless Chrome download (~150–200 MB) go into the skill via `setup.sh`, with
  pinned versions. Ask the user before the first download.
- **Fonts:** everything is local. Reuse `rawcut/assets/fonts`: Inter, Space Grotesk, Mukta, Noto Devanagari and
  Anton. Add one OFL monospace font, such as JetBrains Mono. No network font loading at render time.
- **Icons:** only from permissively licensed sets (e.g. Lucide/ISC, Tabler/MIT). Record each license in
  `assets/LICENSES.md`. The dot-matrix look is a render effect applied to those vectors.
- **Determinism:** animation is driven only by frame number (`useCurrentFrame`, `interpolate`, `spring`).
  No CSS transitions, wall-clock time or `Math.random` without a seed.
- **Rawcut non-negotiables still hold:** originals untouched, immutable versions, workspace path confinement,
  no uploads or paid APIs, and honest reporting of what was measured versus seen.
- **Output:** 1080×1920. 30 fps default, 60 fps optional. H.264 + AAC, matching the existing delivery profiles.

## Approaches considered
| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | **Remotion**: React/CSS compositions rendered frame-exact by headless Chrome | Reaches the UI/glow look directly; mature frame-exact rendering. Its Player/Studio gives scrubbable preview now and can power the project 2 timeline page. Costs a Node toolchain; license free for individuals | **Chosen by the user** |
| B | Our own HTML→frames renderer (Playwright screenshots) | No license terms, but we would rebuild what Remotion already provides (timing model, preview, parallel render); more risk | Rejected |
| C | Extend the existing Pillow engine | Nothing new to install, but glow, blur and UI-card quality stay weak | Rejected |
| — | Motion Canvas | Strong for diagrams, weak for UI-mock screens | Rejected |

## Decided shape of the solution
These are the parts the user decided, plus Claude's calls marked as such.

1. **Where it lives.** A Remotion project inside the skill, `rawcut/remotion/`, with `package.json` and a
   lockfile. The existing `adapters/remotion` stub becomes a real, tested adapter, and `doctor` reports it.
   *(Claude's call)*
2. **Explainer script.** This is the source of truth for one explainer version. It is a YAML file Claude writes:
   theme, series info, and an ordered list of scenes. Each scene has a title and elements. Each element has a
   component type, props, and timing anchors:
   - `on: "word:database"` or `on: "word:database#2"` (the nth occurrence)
   - `at: 12.4`
   - `after: <element>+0.3`
   - `until: …`
   - `state: problem|solution`

   It is validated by a JSON schema, in the same style as the existing `plan.schema.json`. *(Claude's call)*
3. **Compile.** Rawcut resolves word anchors against the word-level transcript of the VO, producing frame
   numbers. It reports anchors that are missing or ambiguous instead of guessing, then writes a props JSON for
   Remotion. *(Claude's call)*
4. **Render.** Remotion renders the picture: scenes, series frame and karaoke captions, all in the theme.
   Rawcut handles the audio as it does today: VO cleanup, optional music with ducking, two-pass loudness to
   −14 LUFS. It then muxes, runs QC, builds the review packet and delivers. Preview renders at half resolution.
   *(Claude's call)*
5. **Voice-first workflow.** The user records the VO. `transcribe` gets word timings, using a `small` or larger
   model for Hinglish. Claude writes the script and the user reviews it. Then preview, review, revise, final.
   Draft-without-VO is allowed with a disclosed `say` placeholder, which is re-timed once the real VO arrives.
   *(The user said they'd speak; recording VO first is Claude's assumption, stated to the user)*
6. **Control by chat.** The existing `revise` flow applies minimal edits to the explainer script.
   `rawcut studio-preview -p P` opens Remotion Studio on the current version for scrubbing. *(Claude's call)*
7. **QC additions:**
   - an element outside the safe area
   - text under the minimum size
   - glyph coverage for Devanagari
   - a word anchor that resolved to nothing
   - a hold time too short to read
   - a caption overlapping a UI element

   Plus the existing loudness and format checks. *(Claude's call)*

8. **Caption script: Roman Hinglish.** *(User decided)*
   - Karaoke captions display Roman script: `ye classic race condition hai`.
   - The `small`+ model may return Devanagari for a Hinglish VO. A transliteration step therefore converts the
     transcript to Roman before display and anchor matching. It must be local and deterministic, e.g.
     `indic-transliteration` or `aksharamukha`.
   - Tech words should come out in their natural English spelling ("database", not "detaabes"). Use a project
     glossary, which Claude can extend, mapping common Devanagari renderings to English spellings.
   - Word anchors match on the Roman form, case- and punctuation-insensitive.
   - The user can correct any caption word in chat. The correction is stored per project and reapplied on
     re-transcription. Low-confidence words are listed for review before the final render.
   - Devanagari still renders correctly when a scene element asks for it. The glyph QC check stays.
9. **Sync truth is the audio, not the transcript.** *(Claude's call, told to the user)*
   - First measure faster-whisper word-timestamp error on the user's real VO, comparing against onsets in the
     audio.
   - If keyed words drift more than 2 frames, add a local forced-alignment stage (CTC/wav2vec2-style aligner
     with Hindi support) in an isolated worker, like the existing ASR worker. Its timings then replace whisper's.
   - Either way, record the measured error in BUILD_STATUS.md.
10. **Branding is a placeholder for now.** *(User decided: decide later)*
    - Themes take series name, handle, episode number and accent colors from a per-workspace
      `brand.yaml`, with obvious placeholder values ("YOUR SERIES", "@yourhandle").
    - Episode number is set per project in the explainer script.
    - Whether `mono-dot` and `neon-hud` are one series or two stays open. The config must allow either: a
      brand can define several series, and each series picks a theme.

## Success criteria
- One real explainer made with the user's own VO. They judge it comparable to the references in a side-by-side
  frame review, and need no tool other than chat (and optionally the Studio scrubber).
- A word-synced element lands within ±1 frame of its word's resolved timestamp (measured in tests). Resolved
  timestamps are within ±2 frames of the word in the audio on the user's real VO (measured, see decision 9).
- The same version renders byte-identical frames across two runs (or the documented reason it can't).
- Tests are in `rawcut-test`:
  - schema and compile unit tests
  - one short real Remotion render (2–4 s) checked by frame sampling
  - end-to-end preview of a fixture VO
- A 60 s reel renders in reasonable time on this M1 Pro. Measure it and record the number in BUILD_STATUS.md.

## Left to the builder
- Exact component APIs, prop names, the internal Remotion file layout, and the animation easing library.
- How the dot-matrix effect is produced (canvas sampling, SVG pattern mask, …), as long as it is deterministic.
- Render concurrency settings, caching of unchanged scenes, and the intermediate format (PNG sequence vs ProRes
  vs H.264 segment).
- Exactly which icons ship first. Cover the nouns in the reference reels: router, laptop, phone, server,
  database, cloud, user, lock, globe, firewall, cache, queue, API, mail, bell, cart.
- Test fixtures (synthetic VO via `say` is fine for tests).
