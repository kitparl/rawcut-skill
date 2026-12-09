# Reference study — extract principles, never copy

```bash
$R reference -p P            # measured style profile -> .studio/projects/P/style_profile.json
```
Measured per reference: duration, aspect, shot-length distribution (median/p10/p90), cuts per minute,
pacing curve (cuts per 5 s), first-cut (hook) timing, brightness/contrast/saturation, 5-color palette +
temperature, motion energy, dips to black, loudness, tempo (only if a reliable pulse), cut-on-beat ratio.
Project references weigh 1.0, `Global_Style_References` 0.5.

**Unknown until you look:** typography, text animation, transitions, camera motion, grade description,
sound-design roles, caption style, ending/CTA. Open each reference's contact sheet, then record what you
actually observed — with confidence and evidence — in a YAML:

```yaml
typography: {value: "condensed bold sans, all caps, 2-3 words per card, centered", confidence: high, evidence: "shots 1-6"}
text_animation: {value: "hard cuts on words, no easing", confidence: medium, evidence: "only stills visible"}
transitions: {value: "hard cuts; one dip to black before CTA", confidence: medium}
sound_design: {value: unknown, confidence: low, evidence: "audio not inspectable from stills"}
transferable_principles: {value: "hook < 1 s; cut every ~0.8 s; text carries the story; CTA held 2 s"}
```
`$R reference -p P --record that.yaml`. Fields you could not inspect stay `unknown` — never invent motion
or sound observations from still frames.

## Using the profile
- Translate to plan decisions: median shot length → clip durations; cuts/min → pacing; palette temperature
  → grade preset; type observations → type system + overrides; cut-on-beat ratio → `beat_sync`.
- Conflicts between references: the brief decides; project references beat global ones.
- Separate **mandatory brand rules** (logo, colors, fonts) from **optional inspiration**.
- Never reuse a reference's footage, music, logos, distinctive graphics or a person's likeness.
