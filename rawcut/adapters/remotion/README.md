# Remotion adapter (optional — not installed)
Status: **not implemented / not tested**. The built-in Pillow engine covers typography and motion graphics.
Why optional: Remotion needs Node + a headless Chromium download, and its license requires a paid company
license for organizations above a small size — the user must confirm licensing before use.
Upgrade path: render a component sequence to ProRes 4444 alpha with `npx remotion render`, ingest it as an
overlay asset (`overlays:` with `layout: full`), keep the canonical timeline as the source of truth.
