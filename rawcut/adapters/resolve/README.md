# DaVinci Resolve (blocked here)
Resolve's scripting API requires DaVinci Resolve Studio running locally with external scripting enabled —
not available in this environment. Handoff path that works without it: `deliver` writes an `.otio`
(Resolve 18+ can import OTIO timelines) plus the graphics alpha layer. Import is unverified until tested
on a machine with Resolve.
