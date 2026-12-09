# Caption templates

- Caption *styles* (clean, box, bold_highlight, minimal) are defined per type system in
  `templates/motion/type_systems.yaml` (`caption:` block) and overridable in the plan's `captions:` section.
- Translation files: SRT with the original cue timings, UTF-8, one cue per block. Example:

```
1
00:00:01,567 --> 00:00:04,200
यह एडिटिंग सिस्टम का
एक छोटा सा परीक्षण है।
```
Use it with `captions: {source: file, file: 04_OUTPUT/<P>/Captions/<P>_hi_translation.srt, kind: translation}`.
