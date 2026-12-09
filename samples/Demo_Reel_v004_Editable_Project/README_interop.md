# Editable handoff — Demo_Reel v004

| File | What it is | Status |
|---|---|---|
| timeline_v004.json | rawcut canonical timeline (source of truth) | native to rawcut — not an NLE project |
| plan_v004.yaml | the edit plan that produced it | human-readable |
| Demo_Reel_v004.otio | OpenTimelineIO (V1 + overlays + audio lanes + graphics markers) | written & re-read OK=True; **NLE import not verified here** (DaVinci Resolve 18+ / Premiere via plugin import OTIO) |
| Demo_Reel_v004.edl | CMX3600 EDL, V1 cuts | cuts only; transitions/speed as comments; **import not verified** |
| Demo_Reel_v004_graphics_alpha.mov | graphics + captions with alpha (ProRes 4444) | place on top track at 00:00:00:00 |

Not portable: grades (recorded as metadata), punch-ins/reframes (metadata), audio ducking/loudness (bake from the final mix).
Media paths are absolute file URLs on this machine; relink if you move the workspace.
