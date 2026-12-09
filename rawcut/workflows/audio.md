# Audio — dialogue first, music second, effects with intent

Signal flow built by the engine (`scripts/rawcut/audio.py`):
clip placement (trim, tempo, gain, fades, delay, pad) → **speech bus** (dialogue + VO, cleanup) → **music bus**
sidechain-ducked by speech → **SFX bus** → sum → two-pass **loudnorm** (linear when possible) → measured again in QC.

Plan controls:
```yaml
audio:
  dialogue: {cleanup: light, gain_db: 0}    # none | light (HPF 80, gentle NR, 2.5:1 comp) | strong (+de-ess, stronger NR)
  music:  [{asset: Music/track.wav, in: 12, at: 0, gain_db: -14, fade_in: 0.6, fade_out: 2.0, duck: true}]
  voiceover: [{asset: Voiceovers/vo.wav, at: "@hook+0.2"}]
  sfx:    [{asset: SFX/whoosh.wav, at: "@b-0.1", gain_db: -10}]
  loudness: {integrated_lufs: -14, true_peak_db: -1.0}   # starting point; set per platform/brand
  ducking: {threshold: 0.03, ratio: 6, attack_ms: 20, release_ms: 450}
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
