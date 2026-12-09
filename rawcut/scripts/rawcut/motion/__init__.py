"""Deterministic motion-graphics & typography engine (Pillow + raqm/HarfBuzz shaping).

Frames are rendered in Python and piped to ffmpeg as RGBA, so timing is frame-exact
and output is reproducible. Text is shaped with HarfBuzz (via raqm) for Devanagari and
other complex scripts; glyph coverage is verified with fontTools to prevent tofu.
"""
