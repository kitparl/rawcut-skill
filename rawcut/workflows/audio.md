# Audio — dialogue first, music second, effects with intent

Signal flow built by the engine (`scripts/rawcut/audio.py`):
clip placement (trim, tempo, gain, fades, delay, pad) → **speech bus** (dialogue + VO, brought to −18 LUFS, cleanup) →
**music bus** ducked by speech → **footage bus** (gently ducked, no cleanup) → **SFX bus** → sum → one constant gain +
true-peak limiter → measured again in QC.

- `gain_db` of music/sfx is **relative to the voice**: a quiet recording no longer changes the balance.
- Footage sound that plays under a voiceover goes to the footage bus by itself. Force it per V1 clip with
  `audio: {as: footage}` or `{as: dialogue}` (someone on camera speaks while a VO also runs).
- QC T17 compares layers while the voice speaks: music 10–26 LU under it, SFX peaks not above voice peaks.
- **Never fold a voice to mono with `-ac 1` or join takes with your own ffmpeg command.** Phones record two mics up to
  1 ms apart and L+R cancels 7–10 dB of the speech range. `rawcut voice` picks the good mic; several takes:
  `$R voice -p P --take 01.m4a --take 02.m4a` (matched loudness, merged transcript).

Plan controls:
```yaml
audio:
  dialogue: {cleanup: light, gain_db: 0}    # none | light (HPF 80, gentle NR, 2.5:1 comp) | strong (+de-ess, stronger NR)
  music:  [{asset: Music/track.wav, in: 12, at: 0, gain_db: -14, fade_in: 0.6, fade_out: 2.0, duck: true}]
  voiceover: [{asset: Voiceovers/vo.wav, at: "@hook+0.2"}]
  sfx:    [{asset: SFX/whoosh.wav, at: "@b-0.1", gain_db: -10}]
  loudness: {integrated_lufs: -14, true_peak_db: -1.0}   # starting point; set per platform/brand
  ducking: {threshold: 0.05, ratio: 3, attack_ms: 20, release_ms: 450}
```
Per V1 clip: `audio: mute | own | {gain_db, lead, lag}` — `lead` = J-cut (sound arrives before picture),
`lag` = L-cut. Transitions crossfade linked audio automatically; hard cuts get 12 ms de-click fades.

Craft rules:
- Music only with a known license (`03_MISC_ASSETS/Music/LICENSES.md` or user statement). Never assume a
  popular song is usable.
- Choose music by energy curve: does it rise into the payoff? Start music at a phrase boundary (`in:`).
- Cut on beats where it serves rhythm, not everywhere (`beat_sync` + tolerance).
- SFX: whooshes only on motion that deserves them; impacts on reveals; ambience to glue cuts; silence before
  a payoff is a tool.
- Don't over-process dialogue; if it's clipped or noisy beyond repair, say so.
- Measure the delivered file, not the source: QC reports integrated LUFS, true peak, sample peak, unexpected
  silence and A/V length. Fix by gain/plan changes, not by ignoring checks.

Tool note (recorded workaround): the final AAC encode uses AudioToolbox `aac_at` when available because the
native ffmpeg 9.1 `aac` encoder produced +6.6 dBTP overshoots on a transient; QC still verifies every file.

See [licensed tracks and effects](studio.md#footage-and-audio) for library selection and local denoise.
