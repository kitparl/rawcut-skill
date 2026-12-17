# Scene kit + automatic sound design — design

Date: 2026-12-17 · Status: approved in chat ("haan banao") · Extends the faceless explainer engine

## Intent and why
The user wants reels where sound and picture tell the same story, like a premium editor would do it:
- a train moving on screen comes with train sound
- rain shown comes with rain sound
- cards land with a whoosh
- under all of it, a light mood bed

Scenes cannot be listed in advance: each video's needs differ. Claude reads each script and decides what to
show and hear. Everything must be license-safe.

## Decisions
These came from the user, or are Claude's calls the user approved in the design summary.
1. **A visual kit of composable blocks** in both themes (mono-dot, neon-hud). *(User chose the kit.)*
   - `weather`: rain, snow, fog, sun, wind. A full-frame layer with an intensity setting.
   - `mover`: car, train, bike, bus, truck, plane, walker. Moves along a polyline path in its box, with an
     optional trail and a speed setting.
   - `crowd`: one person, a queue or a cluster, with an optional highlighted person.
   - `place`: city skyline, office, shop, home, station, school. A backdrop with an optional label.
2. **Backup for anything outside the kit:** a per-video custom component. *(User decided.)*
   - Claude writes it in `remotion/src/custom/<Project>/<Name>.tsx` and registers it as element type
     `custom` with `props.component: <Name>`.
   - It must be reviewed with rendered stills and pass QC before use.
   - It follows the element contract: draw only inside the box, frame-driven, no randomness without a seed.
3. **Automatic sound, timed to the picture.** *(Approved design.)*
   - **UI sounds.** Each element's entrance gets a sound by component type:
     - title_card → soft boom
     - cards (code, chat, form, list, social, notification, browser, phone) → whoosh
     - notification → ding
     - terminal → typing for its typing span
     - diagram edges → zip
     - counter → tick-up
     - end_card → pop
   - **Ambience.** It follows the visual for exactly its on-screen span:
     - weather rain → rain loop; wind → wind
     - mover train → rumble plus wheel clacks; car/bus/truck → engine hum; plane → jet whoosh
     - place city → traffic hum
   - **Mood bed.** A very quiet synthesized pad: minor/tense colors in `problem` scenes, major/bright in
     `solution`, neutral otherwise. It cross-fades at scene changes.
   - **Levels.** Everything sits under the voice: UI ≈ −22 dB, ambience ≈ −28 dB, bed ≈ −30 dB relative to
     the voice. Existing ducking and loudness still apply.
   - **Overrides.** Per element `sfx: off|<name>`, per explainer `sound: {ui: on|off, ambience: on|off,
     bed: on|off, level: -3..+3 dB}`. Chat requests map to these.
4. **License-safe sources.** *(Approved.)*
   - All built-in sounds are synthesized by rawcut's own code: deterministic, seeded, cached as WAV files. They
     are original works, so there is no third-party license.
   - Optional: `rawcut sound fetch "<query>"` searches Freesound for **CC0 only**, using `FREESOUND_API_KEY`
     from the environment. It downloads to `03_MISC_ASSETS/_sfx/cc0/` with provenance JSON (id, author, URL,
     license). It is used only when Claude asks for a named sound the synth library lacks.
   - Without a key, the tool says so and uses the closest synthesized sound.
5. **Deterministic and cacheable.** Generated sound files are keyed by (name, params, seed, synth version).
   Sound cues are compiled into the timeline as ordinary `audio.sfx` items, so the existing mixer, ducking,
   loudness, QC and versions handle them.

## Goals
- A plan with `weather`/`mover`/`crowd`/`place` elements renders with the matching visuals and sounds and no
  hand-written audio.
- Every UI cue lands on its element's entrance frame (±1 frame). Ambience spans match element visibility
  (±1 frame).
- Integrated loudness still ends at −14 LUFS ±1. The voice stays dominant: measured voice-only vs full-mix
  loudness differs by ≤ 1.5 LU.
- `sound fetch` never downloads a non-CC0 sound (tested with a stubbed API).

## Non-goals
- Photo-real scenes.
- AI music or AI video.
- Music from third-party libraries (the user set that topic aside).
- A user-facing sound browser.

## Anti-goals
- Sounds louder than the voice, or constant clutter. Default UI sounds only on entrances, never on exits.
- Any sound without a recorded source/license.
- Nondeterministic renders.

## Constraints
Local synthesis (numpy + ffmpeg). Remotion rules from the explainer spec still hold. The Freesound key comes
from the environment only and is never written to files or logs.

## Approaches considered
| | Approach | Decision |
|---|---|---|
| A | Composable kit + auto sound mapping | **Chosen by the user** |
| B | New component code per video | **Backup** (custom components) |
| C | AI-generated clips | Rejected (paid, off-style) |
| Sound 1 | Synthesized library (rawcut code) | **Chosen**, default |
| Sound 2 | Freesound CC0 on demand | Optional, needs key |

## Left to the builder
- Synthesis recipes.
- Exact icon picks for movers and places (Lucide, ISC).
- Particle counts.
- The precise mood-bed chord voicings within the stated character.
