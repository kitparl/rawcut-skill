# Type Packs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Four content-matched typography packs (fonts + caption animation + keyword highlight + title entrance) for the explainer engine, chosen automatically per video.

**Architecture:** A pack is data, defined once in Python (`explainer/typepacks.py`: selection, font files for QC) and once in TS (`remotion/src/typepacks.ts`: faces + animation kinds). `compile_explainer` resolves the pack and marks emphasised caption words; props carry `typePack`. On the Remotion side `getTheme(name, accent, pack)` overrides `theme.fonts` with the pack's fonts and attaches `theme.pack`, so every component using `stack()` picks the new fonts for free; only Captions and TitleCard read the animation kinds.

**Tech Stack:** Python 3 (pytest, jsonschema, fonttools), Remotion/React/TypeScript, OFL fonts from github.com/google/fonts.

**Spec:** `docs/superpowers/specs/2026-12-17-type-packs-design.md`

## Global Constraints

- Pack names exactly: `bold-viral`, `clean-creator`, `editorial`, `hype`. Default `clean-creator`.
- Fonts are local files under `rawcut/assets/fonts/<Folder>/` with `OFL.txt`; never loaded from the network at render time; a missing font fails the render (keep `cancelRender`).
- Every pack must cover Devanagari (QC X05 must pass on Hindi text for every pack).
- A caption word is fully legible ≥ 4 frames before the next word starts (animation in-ramp ≤ 4 frames at 30 fps, scaled by fps/30).
- At most 1 emphasised word per caption cue.
- Colour themes (`mono-dot`, `neon-hud`) unchanged; packs never set colours other than the keyword highlight, which uses `theme.accent` (bold-viral box: `#FFE14D` yellow; hype: `theme.problem`).

**Builder calls (deviations from spec table, recorded here):** `editorial` uses existing Inter (tight tracking −0.03em) + Instrument Serif Italic, and Noto Serif Devanagari instead of Tiro (already bundled). `hype` uses existing Anton; Bebas Neue skipped (YAGNI). All packs' fonts are loaded at startup (fonts.ts runs before props are known); cost is a few MB, local.

**Fonts to download** (raw.githubusercontent.com/google/fonts/main/ofl/…): `montserrat/Montserrat[wght].ttf` + `OFL.txt`; `poppins/Poppins-SemiBold.ttf`, `Poppins-Bold.ttf`, `Poppins-Black.ttf` + `OFL.txt`; `baloo2/Baloo2[wght].ttf` + `OFL.txt`.

| pack | display | body | devanagari | caption anim | keyword | title anim | uppercase |
|---|---|---|---|---|---|---|---|
| bold-viral | Montserrat 900 | Montserrat 800 | Poppins | `pop` (window of ≤3 words) | `box` | `slam-stagger` | yes |
| clean-creator | Poppins 600 | Poppins 600 | Poppins | `pill` (full cue) | `color` | `slide-blur` | no |
| editorial | Instrument Serif | Inter | Noto Serif Devanagari | `fadeup` (full cue) | `serif` | `fade-track` | no |
| hype | Anton | Anton | Baloo 2 | `slam` (1 word) | `fill` | `slam-flash` | yes |

## Review Focus

1. **Hindi captions in every pack** — Devanagari must render with no tofu; Montserrat/Anton lack Devanagari, so the stack must fall to the pack's devanagari face. Test: Task 1 `test_every_pack_covers_devanagari`, Task 4 `test_pack_caption_devanagari_renders`.
2. **One long word in `slam`/`pop` mode** ("authentication", "डेटाबेसकनेक्शन") — must shrink to fit the caption band, never clip. Test: Task 4 `test_long_slam_word_fits_band`.
3. **Old plans with no `type_pack`** — must still validate and render (default `clean-creator`). Test: Task 2 `test_pack_defaults_to_clean_creator`.
4. **Cue with no emphasis candidate** — no word marked, no crash. Test: Task 2 `test_emphasis_none_when_no_candidates`.
5. **Explicit emphasis word never spoken** — silently ignored (no error, nothing marked; auto rules stay off because an explicit list was given). Test: Task 2 `test_explicit_emphasis_unknown_word_ignored`.

---

### Task 1: Fonts + Python pack registry + QC glyph coverage

**Files:**
- Create: `rawcut/assets/fonts/Montserrat/`, `rawcut/assets/fonts/Poppins/`, `rawcut/assets/fonts/Baloo2/` (downloaded files above)
- Create: `rawcut/scripts/rawcut/explainer/typepacks.py`
- Modify: `rawcut/scripts/rawcut/explainer/qc.py` (`FONT_FILES`, `_cmap`, X05 expected text)
- Modify: `rawcut/assets/LICENSES.md` (fonts row: add Montserrat, Poppins, Baloo 2)
- Test: `rawcut/tests/test_type_packs.py`

**Interfaces:**
- Produces: `PACKS: dict[str, dict]` with keys `fonts: list[str]` (paths relative to `assets/fonts`), `default: bool`; `PACK_NAMES: tuple[str, ...]`; `DEFAULT_PACK = "clean-creator"`.
- Produces: `qc._cmap(theme: str, pack: str | None = None) -> frozenset` (union of theme files + `PACKS[pack]["fonts"]`).

- [ ] **Step 1: Download fonts** with `curl -fL` into the folders above; verify each is a TrueType file (`file` says "TrueType"). Add LICENSES.md names.
- [ ] **Step 2: Write failing tests** in `tests/test_type_packs.py`:

```python
def test_pack_names():
    from rawcut.explainer.typepacks import PACK_NAMES, DEFAULT_PACK
    assert PACK_NAMES == ("bold-viral", "clean-creator", "editorial", "hype") and DEFAULT_PACK == "clean-creator"

def test_pack_font_files_exist():
    from rawcut.config import skill_path
    from rawcut.explainer.typepacks import PACKS
    for name, p in PACKS.items():
        for f in p["fonts"]:
            assert skill_path("assets", "fonts", *f.split("/")).exists(), (name, f)

@pytest.mark.parametrize("pack", ["bold-viral", "clean-creator", "editorial", "hype"])
def test_every_pack_covers_devanagari(pack):
    from rawcut.explainer.qc import _cmap
    cmap = _cmap("mono-dot", pack)
    assert all(ord(c) in cmap for c in "धीरे चलो डेटाबेस ₹" if not c.isspace())

def test_qc_x05_uses_pack_fonts():
    # a glyph only the pack's font has must not be flagged when that pack is active
    from rawcut.explainer.qc import _cmap
    assert _cmap("mono-dot", "hype") >= _cmap("mono-dot")
```

- [ ] **Step 3: Run** `cd rawcut && python -m pytest tests/test_type_packs.py -v` → FAIL (module missing).
- [ ] **Step 4: Implement** `typepacks.py` (PACKS fonts per table: bold-viral `Montserrat/Montserrat[wght].ttf`, `Poppins/Poppins-Bold.ttf`; clean-creator `Poppins/Poppins-SemiBold.ttf`; editorial `Inter/Inter[opsz,wght].ttf`, `InstrumentSerif/InstrumentSerif-Italic.ttf`, `NotoSerifDevanagari/NotoSerifDevanagari[wdth,wght].ttf`; hype `Anton/Anton-Regular.ttf`, `Baloo2/Baloo2[wght].ttf`) and extend `_cmap`; in `explainer_checks` call `_cmap(props.get("theme","neon-hud"), props.get("typePack"))`, X05 expected `"theme + pack fonts + Mukta"`.
- [ ] **Step 5: Run** the new tests and `python -m pytest tests/test_explainer_unit.py -k qc -v` → PASS.
- [ ] **Step 6: Commit** `feat(explainer): bundle type-pack fonts and pack-aware glyph QC`.

### Task 2: Pack selection + keyword emphasis in compile

**Files:**
- Modify: `rawcut/scripts/rawcut/explainer/typepacks.py` (add `choose_pack`, `mark_emphasis`)
- Modify: `rawcut/scripts/rawcut/explainer/compile.py` (~L115 resolve pack; return dict adds `"typePack"`; captions pass through `mark_emphasis`)
- Modify: `rawcut/schemas/explainer.schema.json` (`type_pack` enum; `captions.emphasis: array of string`)
- Test: `rawcut/tests/test_type_packs.py`

**Interfaces:**
- Consumes: `PACK_NAMES`, `DEFAULT_PACK` (Task 1).
- Produces: `choose_pack(section: dict, series: dict, texts: list[str]) -> str`; `mark_emphasis(cues: list[dict], explicit: list[str] | None, title_words: set[str]) -> list[dict]` — adds `"em": True` to at most one word per cue. Props key `typePack: str`; caption word key `em: bool` (only present when true).

Selection order: `section["type_pack"]` → `series["type_pack"]` → heuristic over lower-cased `texts` (scene titles + element string props) by keyword hit counts, ties → default:
- hype: `breaking, shocking, news, banned, record, viral, war, scam, exposed, khatarnak, sach`
- bold-viral: `money, paisa, ₹, %, crore, lakh, rich, salary, habit, success, mindset, income`
- editorial: `story, history, kahani, journey, once, itihas, legend`
- none → `clean-creator`.

Auto emphasis (when no explicit list): first word per cue that matches, in priority: contains a digit / `₹` / `%`; else lower-cased word is in `title_words` (words of title_card texts, len ≥ 4). Explicit list: match case-insensitively on word text; when given, auto rules are off.

- [ ] **Step 1: Write failing tests:**

```python
def test_pack_explicit_wins():        choose_pack({"type_pack": "hype"}, {"type_pack": "editorial"}, ["money"]) == "hype"
def test_pack_series_fallback():      choose_pack({}, {"type_pack": "editorial"}, ["money"]) == "editorial"
def test_pack_heuristic():            choose_pack({}, {}, ["Salary ka 50% kahan jaata hai"]) == "bold-viral"
def test_pack_defaults_to_clean_creator(): choose_pack({}, {}, ["race condition in Go"]) == "clean-creator"
def test_emphasis_marks_number_once():   # cue words ["90%", "log", "1", "galti"] -> only "90%" has em
def test_emphasis_uses_title_words():    # title_words {"cache"}; cue ["ye","cache","hai"] -> "cache" em
def test_emphasis_none_when_no_candidates():  # no em keys anywhere
def test_explicit_emphasis_unknown_word_ignored():  # explicit ["xyz"] -> no em, no error
def test_compile_sets_type_pack():    # compile_explainer(_section(type_pack="hype"), ...)["typePack"] == "hype"
def test_schema_rejects_unknown_pack():  # validate_section(dict(_section(), type_pack="comic")) non-empty
```
(write them as real asserts; reuse `_section`, `WORDS`, `BRAND`, `F30` by importing from `tests/test_explainer_unit.py` helpers or copying the minimal fixture.)

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `choose_pack`, `mark_emphasis`, schema fields, compile wiring (`texts` = scene titles + `qc._strings` of element props; `title_words` from `title_card` elements).
- [ ] **Step 4: Run** `python -m pytest tests/test_type_packs.py tests/test_explainer_unit.py -v` → PASS (existing tests unchanged).
- [ ] **Step 5: Commit** `feat(explainer): choose type pack from content and mark caption keywords`.

### Task 3: Remotion pack registry, fonts, theme wiring, TitleCard

**Files:**
- Create: `rawcut/remotion/src/typepacks.ts`
- Modify: `rawcut/remotion/src/fonts.ts` (add faces: Montserrat `100 900`, Poppins 600/700/900, Baloo 2 `400 800`, Anton 400, Instrument Serif italic 400, Noto Serif Devanagari `100 900`)
- Modify: `rawcut/remotion/src/themes/index.ts` (`Theme.pack: TypePack`; `getTheme(name, accent?, pack?)`)
- Modify: `rawcut/remotion/src/types.ts` (`ExplainerProps.typePack?: string`; caption word `em?: boolean`)
- Modify: `rawcut/remotion/src/Explainer.tsx`, `rawcut/remotion/src/Gallery.tsx` (pass `p.typePack` to `getTheme`)
- Modify: `rawcut/remotion/src/components/TitleCard.tsx` (title anim per pack; uppercase from pack)
- Test: `rawcut/tests/test_explainer_render.py`

**Interfaces:**
- Produces (TS): `type TypePack = {name: string; fonts: {display: string; body: string; devanagari: string; serif?: string}; displayWeight: number; bodyWeight: number; uppercase: boolean; caption: 'pop' | 'pill' | 'fadeup' | 'slam'; keyword: 'box' | 'color' | 'serif' | 'fill'; title: 'slam-stagger' | 'slide-blur' | 'fade-track' | 'slam-flash'; sizeMul: number}`; `getPack(name?: string): TypePack` (unknown → clean-creator). `sizeMul`: 1.15 for hype (condensed), else 1.
- `getTheme` keeps `theme.fonts.mono` from the colour theme; display/body/devanagari come from the pack; `displayWeight` from pack.

Title anims (all frame-deterministic, from `el.inF`): `slam-stagger` each word scale 1.35→1 over 5 frames, staggered 3 frames; `slide-blur` translateY 30u→0 + `filter: blur(8u→0)` over 8 frames; `fade-track` opacity 0→1 with letterSpacing 0.12em→−0.02em over 12 frames; `slam-flash` scale 1.5→1 over 4 frames + white overlay opacity 0.6→0 over 6 frames.

- [ ] **Step 1: Write failing render test:**

```python
@pytest.mark.parametrize("pack", ["bold-viral", "clean-creator", "editorial", "hype"])
def test_pack_title_renders(pack, tmp_path):
    from rawcut.explainer.remotion import render_still
    p = _scene_props("mono-dot"); p["typePack"] = pack
    p["scenes"][0]["elements"] = [{"id": "t", "type": "title_card", "props": {"text": "RACE CONDITION"},
        "box": {"x": 0.06, "y": 0.3, "w": 0.81, "h": 0.25}, "inF": 0, "outF": 90, "enter": "none", "exit": "none"}]
    a = np.asarray(Image.open(render_still(p, tmp_path / f"{pack}.png", frame=40, scale=0.5)).convert("L"), np.float32)
    assert (a[int(0.3*960):int(0.55*960)] > 128).sum() > 500

def test_packs_look_different(tmp_path):  # bold-viral vs editorial stills of the same props differ: mean abs diff > 2
```

- [ ] **Step 2: Run** `python -m pytest tests/test_explainer_render.py -k pack -v` → FAIL (renders identical / typePack ignored).
- [ ] **Step 3: Implement** typepacks.ts, fonts, theme wiring, TitleCard anims. Copy new fonts into `remotion/public/fonts` (`cp -R assets/fonts/. remotion/public/fonts/`, as `setup.sh --remotion` does).
- [ ] **Step 4: Run** `python -m pytest tests/test_explainer_render.py -v` → all PASS (existing `test_scene_stills_render`, gallery, determinism included).
- [ ] **Step 5: Commit** `feat(remotion): type packs drive fonts and title entrance`.

### Task 4: Animated captions per pack

**Files:**
- Modify: `rawcut/remotion/src/components/Captions.tsx`
- Test: `rawcut/tests/test_explainer_render.py`

**Interfaces:**
- Consumes: `theme.pack` (Task 3), caption word `em` (Task 2).

Behaviour (`r = Math.max(1, Math.round(4 * fps / 30))` = in-ramp frames):
- **window:** `pop` shows the ≤3-word group containing the current word (groups = consecutive chunks of 3 in the cue); `slam` shows only the current (last started) word; `pill`/`fadeup` show the full cue.
- **pop:** word appears at its `inF`, scale 0.6→1.08 (frame r) →1 (frame r+3). **slam:** scale 1.4→1 over r frames + translateX ±3u jitter for 2 frames (sign from `rand.ts` seeded by word index). **pill:** rounded rect (`theme.accent` at 0.9, radius 99) behind the current word, x/width interpolated from previous word over r frames; upcoming words at 45% opacity like today. **fadeup:** each word opacity 0→1, translateY 12u→0 over r frames.
- **keyword (`em`):** `box` = `#FFE14D` background, black text, padding 0.1em 0.25em, rotate −2deg; `color` = `theme.accent` text; `serif` = pack `fonts.serif` italic, 1.1× size; `fill` = `theme.problem` text + 2u stroke black (`WebkitTextStroke`).
- **size:** base `width * 0.05 * pack.sizeMul` (pop/slam: ×1.5); for pop/slam shrink so the widest visible line fits: `size = min(size, band.w*width / (chars * 0.62))`.
- `textTransform` uppercase when `pack.uppercase`.

- [ ] **Step 1: Write failing tests:**

```python
def test_pop_caption_animates(tmp_path):         # bold-viral: still at word inF+1 vs inF+8 differ in band (mean abs diff > 1)
def test_slam_shows_one_word(tmp_path):          # hype, frame 30 (word "race"): lit pixel columns in band span < 50% of band width
def test_long_slam_word_fits_band(tmp_path):     # hype, one word "authentication-middleware": no lit pixels in the 2% margins left/right of frame
@pytest.mark.parametrize("pack", [...4 packs])
def test_pack_caption_devanagari_renders(pack, tmp_path):  # caption words "धीरे","चलो": band has > 200 bright px
```
Keep existing `test_karaoke_highlights_spoken_word` passing (default pack).

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** Captions.tsx per above.
- [ ] **Step 4: Run** `python -m pytest tests/test_explainer_render.py -v` → PASS. Render one full preview of `examples/` explainer (or the template) per pack and look at 3 stills each for overlap/clipping.
- [ ] **Step 5: Commit** `feat(remotion): pop/pill/fade/slam captions with keyword highlight`.

### Task 5: Docs for the planning agent

**Files:**
- Modify: `rawcut/workflows/explainer.md` (new "Type packs" section: table of pack → content fit, `type_pack:` and `captions.emphasis:` examples, series default `type_pack` in brand.yaml)
- Modify: `rawcut/templates/plans/explainer_template.yaml` (add commented `# type_pack: clean-creator` and `# emphasis: [...]`)
- Modify: `rawcut/CHANGELOG.md`

- [ ] **Step 1:** Write the docs; instruct the agent to set `type_pack` explicitly from topic/tone and list 1–3 emphasis words for the hook.
- [ ] **Step 2: Run** full suite `cd rawcut && python -m pytest -q` → all pass (template test `test_template_covers_every_component_type` still green).
- [ ] **Step 3: Commit** `docs(explainer): type pack guide for planners`.
