# Revise — change only what was asked

For a [Studio](dashboard.md) revision, run `$R context -p P` first. Check the latest pending revision brief against its source render, read the annotated PNGs and use its source version below. An external preview needs a verified plan. Keep unaffected sections and leave resolution to the reviewer.

```bash
$R revise -p P --from 3 --instruction "first three seconds more engaging"
# edit .studio/projects/P/plans/draft.yaml (a copy of plan v3 with the instruction in its header)
$R build -p P --plan .studio/projects/P/plans/draft.yaml        # -> v4, parent 3, diff + affected ranges
$R render -p P --preview && $R review -p P
```
- Versions are immutable; v3 (and its renders) stay untouched. Approved versions are read-only.
- Translate the instruction into precise plan edits; keep stable ids; protect everything else
  (protected: approved elements, exact text, brand rules). Make dependent fixes only when required (e.g.
  moving a clip → re-anchor its title) and say so.
- The diff (`timelines/diff_vA_vB.json`) lists added/removed/changed items and affected frame ranges —
  review those ranges densely and the whole file technically.
- Segments that didn't change are reused from cache (fast).

Instruction → plan mapping examples:
| Request | Change |
|---|---|
| "First 3 s more engaging" | stronger hook shot first, earlier/bolder title, punch_in, cut on first beat |
| "Remove the boring middle, keep the ending" | drop/trim middle V1 items; keep tail ids; re-anchor graphics |
| "Typography more premium, less animated" | `type_system: luxury` or editorial; `animation: {in: fade, stagger: 0.12}`; fewer words |
| "Hindi captions, highlight important words" | `captions.language: hi` + translated SRT (`source: file`) or Hindi transcript; `style: bold_highlight`, `word_highlight` |
| "Change the music but keep the cuts" | swap `audio.music`; **disable beat_sync** so cuts don't move |
| "At 00:12.400 replace this shot with the product close-up" | find the V1 item covering 12.4 s (`$R timeline`), replace asset/in/out with same duration |
| "Make a 16:9 version from the approved reel" | copy plan, `output.profile: landscape`, re-check focus/fit and text positions; new version |
| "Same style as our approved project X" | read X's plan + style + knowledge; apply as overrides |

After the user reacts: store the feedback (`workflows/learn.md`). A one-off exception is not a global rule.
