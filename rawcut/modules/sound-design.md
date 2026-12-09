# Sound design

Layers, in priority: dialogue/VO → music → ambience → effects → silence. The engine provides placement,
cleanup, ducking, fades and loudness; you decide what each layer is *for*.

- **Dialogue**: intelligibility first. `light` cleanup for most phone/lav audio; `strong` only for noisy rooms
  (risk: watery artifacts — listen-check is impossible here, so prefer light and note it). Keep natural pauses
  unless pacing demands removal. J-cuts (`lead`) pull the viewer into the next shot; L-cuts (`lag`) let a line
  breathe over the reaction.
- **Music**: pick by energy curve and genre, start on a phrase (`in`), end on a phrase or fade 1.5–3 s. Duck
  under speech (sidechain, release ~450 ms so it swells back between sentences). Music only with known rights.
- **Beat use**: cut on beats in music-led pieces (`beat_sync`), but land important cuts on *phrases/downbeats*;
  dialogue-led pieces cut on speech, not beats.
- **SFX**: whoosh on fast motion/transitions you actually show; hit/impact on reveals and title landings; risers
  into payoffs; UI clicks for screen recordings. Anchor them to clips (`at: "@clip-0.1"`). −6 to −14 dB under
  music is typical; less is more.
- **Silence**: a beat of near-silence before the payoff line or reveal is one of the strongest tools.
- **Loudness**: −14 LUFS integrated / −1 dBTP is a sensible online starting point; broadcast or client specs
  override (e.g. −23 LUFS EBU R128, −24 LKFS ATSC A/85). The delivered file is measured, not the stems.
- Stems: not exported by default; ask if the client needs dialogue/music/SFX stems (bus outputs can be added).
