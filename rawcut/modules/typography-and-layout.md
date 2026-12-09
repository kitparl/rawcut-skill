# Typography, layout & motion components

Sizes are tokens (`display, h1, h2, body, label, caption, stat`) = fractions of the frame's short side, or a
float < 1 (fraction) / ≥ 1 (px at full res). Colors are tokens (`ink, muted, accent, bg, bg2, plate, shadow`) or
hex. Positions: slots `center, upper, upper_third, lower, lower_third, top, bottom, caption` (inside the
platform safe area; centered items sit on the frame's center line) or `[x, y]` normalized frame coords.
`align: left|center|right`. Text over footage gets an automatic soft shadow (`shadow: false` to disable).

## Choosing a type system  {#choosing}
| Tone | System | Character |
|---|---|---|
| Magazine, lifestyle, story | `editorial` | Instrument Serif display + Inter; masked line-rise; calm |
| Corporate, design, data | `swiss_minimal` | Inter bold, tight tracking, left-aligned, one red accent, wipes |
| Luxury, fashion, hospitality | `luxury` | Playfair + wide-tracked caps; slow blur-fades; minimal motion |
| Creator / high-energy shorts | `bold_social` | Anton caps, yellow accent, pop-ins per word, bold captions |
| Product / tech / SaaS | `tech_clean` | Space Grotesk, cyan accent, slide-ups, counters |
| Documentary / interviews | `documentary` | Neutral Inter, lower thirds and captions that never compete |
Devanagari pairs automatically (Noto Serif/Sans Devanagari, Mukta for bold_social). Override anything:
`style.overrides: {colors: {accent: "#..."}, fonts: {display: {family: "Brand Sans", weight: 700}}}` — brand
fonts go in `03_MISC_ASSETS/Fonts/` (licensed by the user); `$R fonts` lists what's available.

## Animation spec (any text component: `props.animation`)
`{in: rise|fade|fade_up|slide_up|slide_left|slide_right|pop|scale|blur|wipe|typewriter|track|none,
  out: fade|rise_out|fall|blur_out|wipe_out|scale_out|none, in_dur, out_dur, stagger, granularity: block|line|word|char,
  ease: out_expo|editorial|spring|spring_snappy|in_out_sine|cubic-bezier(a,b,c,d)…}`
Devanagari is never letter-spaced or split inside a conjunct (char granularity animates whole runs).

## Components
| component | key props |
|---|---|
| `title` | `text`, `kicker`, `subtitle`, `emphasis: [words]`, `position`, `align`, `role` (display/h1), `size`, `color`, `plate: true` |
| `text` | `text`, `role`, `size`, `weight`, `color`, `position`, `align`, `max_width` (0-1 of safe width), `emphasis`, `case` |
| `kinetic` | `mode: swap` (phrases replace each other) · `stack` (lines accumulate) · `words` (reveal at `words_at` times); `phrases: [{text, at, dur?, emphasis, size}]` or `text` + `words_per_phrase` |
| `lower_third` | `name`, `role`, `align`, `y` (default: just above the bottom UI zone), `bar_color` |
| `quote` | `text`, `attribution`, `emphasis`, `position` |
| `stat` | `value`, `from`, `prefix`, `suffix`, `decimals`, `label`, `count_dur`, `position` |
| `bar_chart` | `items: [{label, value}]`, `title`, `unit`, `max`, `rect: [x,y,w,h]`, `color`, `stagger` |
| `callout` | `target: [x,y]`, `label`, `label_position: [x,y]`, `color` |
| `logo` | `path` (asset ref), `width` (0-1), `position`, `reveal: fade|scale|blur|wipe` |
| `end_card` | `headline`, `cta`, `handle`, `cta_color` |
| `captions` | (from `captions:` in the plan) style `clean|box|bold_highlight|minimal`, `position`, `word_highlight` |
| `progress_bar` | `position: top|bottom`, `thickness`, `color` |
| `shape` | `kind: rect|circle`, `rect: [x,y,w,h]`, `color`, `radius`, `draw_on` |
| `image` | `path`, `rect`, `fit: contain|cover`, `radius`, `animation` |
| `scrim` | `where: bottom|top|full`, `height`, `strength` — legibility over busy footage |
| `background` | `spec` (same as color cards), `drift` |

Engine layout rules: captions lift above a concurrent lower third; QC flags text outside the safe area,
below readable size (2.6% of short side), too-short holds (3.2 words/s + 0.5 s), missing glyphs and any
two text elements colliding.

## Craft
- Hierarchy: one dominant element per frame; kicker small/tracked, headline large, supporting text muted.
- Line breaks are balanced automatically; still write lines that break on meaning ("The quiet art / of mornings").
- Max ~7 words per on-screen beat in shorts; hold ≥ reading time; enter on the beat or the spoken word.
- Contrast: busy footage → `scrim` or `plate: true`, not thicker shadows.
- Motion: one entrance style per piece; stagger 0.05–0.12 s; easing out (expo/editorial), never linear;
  exits faster than entrances; nothing moves without a reason.
- Avoid template look: vary position/scale between beats, use negative space, align to a grid (left edge of
  the safe area for swiss/tech), let some beats be text-only.
