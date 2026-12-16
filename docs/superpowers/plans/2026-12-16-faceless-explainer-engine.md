# Faceless Explainer Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let rawcut turn the user's recorded Hinglish voiceover plus a Claude-written scene script into a premium
9:16 animated explainer (UI mocks, diagrams, dot-icons, karaoke captions), rendered by Remotion and synced to
spoken words.

**Architecture:**
- A plan YAML gains an `explainer:` section. The rawcut Compiler resolves its word anchors against a Roman-script
  word list, built from the VO transcript, and emits one V1 clip of type `explainer` carrying frame-exact props.
- The renderer hands that clip to a Remotion adapter (`npx remotion render`, cached by props hash).
- Everything else is unchanged and reused: versions, audio mix/loudness, QC, review, revise, deliver.

**Tech Stack:**
- Remotion 4 (React 18/19, TypeScript), Node 22 (nvm)
- Python 3.12 venv: `indic-transliteration`, existing rawcut modules
- ffmpeg-full, pytest

**Spec:** `docs/superpowers/specs/2026-12-16-faceless-explainer-engine-design.md`

## Global Constraints
- Output: 1080×1920. 30 fps default, 60 fps optional. H.264 + AAC, through the existing delivery profiles.
- Loudness target: −14 LUFS integrated, using the existing two-pass normalize. No new audio code.
- Determinism: animation only from frame number (`useCurrentFrame`, `interpolate`, `spring`). No CSS
  transitions, no `Date`, no unseeded `Math.random`. The same version must render identical frames.
- Fonts are local only, from `rawcut/assets/fonts`, plus one added OFL monospace font. No network font loading at
  render time.
- Icons only from permissively licensed sets (Lucide/ISC, Tabler/MIT). World map from public-domain data (Natural
  Earth). Every license is recorded in `rawcut/assets/LICENSES.md`.
- Ask the user before the first Remotion/Chrome download (~150–200 MB) and before any font or icon download.
- Captions display **Roman Hinglish**. Tech words use English spelling via a glossary. Word anchors match the
  Roman form, case- and punctuation-insensitive.
- Brand placeholders: `"YOUR SERIES"`, `"@yourhandle"`. A brand may define several series, and each series picks a
  theme (`mono-dot` | `neon-hud`).
- Sync: a word-synced element lands within ±1 frame of the word's resolved timestamp. Resolved timestamps are
  within ±2 frames of the word in the audio on the user's real VO (measured).
- No copying reference branding ("ALGO REELS", watermarks, exact layouts).
- Third-party logos are off by default. Real-company numbers must carry `source:`, or render an "illustrative"
  label.
- Remotion license: free for this user (individual). Record that in `adapters/remotion/README.md`.
- Rawcut rules hold: originals untouched, immutable versions, workspace path confinement, honest
  measured/seen/inferred reporting.

## Review Focus
1. **The same word spoken several times, with no `#n`.** The user expects a clear error listing each occurrence
   and its time, not a silent pick of the first. Test: Task 3,
   `test_ambiguous_word_anchor_lists_occurrences`.
2. **Re-transcription after a model change shifts word indices.** The user's caption corrections must still apply
   to the right words. Test: Task 2, `test_corrections_survive_reindexing`.
3. **An anchor lands in silence or after the VO ends, or an element ends before it starts.** The user expects a
   compile error naming the element, never an invisible element. Test: Task 3,
   `test_out_before_in_and_past_end_rejected`.
4. **Remotion/Chrome missing or a render crashing mid-way.** The user expects a `StudioError` with a fix hint, and
   no half-written segment cached or registered. Test: Task 4, `test_failed_render_leaves_no_cache`.
5. **Devanagari text inside an element while the theme font is Latin-only.** It must render through the fallback
   chain, not as tofu. Test: Task 6, `test_devanagari_falls_back_without_tofu`.

---

## File Structure

```
rawcut/
  remotion/                         # Node project (new)
    package.json, package-lock.json, tsconfig.json, remotion.config.ts
    public/fonts/                   # copied from assets/fonts by setup.sh (gitignored)
    src/index.ts                    # registerRoot
    src/Root.tsx                    # <Composition id="Explainer"> + id="Gallery" (component stills)
    src/Explainer.tsx               # scenes → elements, SeriesFrame, Captions
    src/timing.ts                   # visibility/enter/exit progress from frame + element timing
    src/themes/{index,monoDot,neonHud}.ts
    src/components/                 # one file per component (see Tasks 5–7)
    src/data/worldDots.json, src/icons/   # generated assets (Task 7)
  scripts/rawcut/explainer/
    __init__.py
    words.py        # Roman word list: transliteration, glossary, corrections
    anchors.py      # timing-anchor resolution
    compile.py      # explainer section → Remotion props (+ layout boxes)
    remotion.py     # adapter: availability, render, still, studio
    brand.py        # brand.yaml loading + series → theme
    sync.py         # measure transcript-vs-audio word timing error
    qc.py           # explainer-specific QC checks
  schemas/explainer.schema.json
  templates/plans/explainer_template.yaml
  templates/brand/brand.yaml
  config/hinglish_glossary.yaml
  workflows/explainer.md
  tests/test_explainer_unit.py, tests/test_explainer_render.py
Modified:
  scripts/rawcut/plan.py (Compiler: explainer → V1)
  scripts/rawcut/render.py (segment(): type explainer)
  scripts/rawcut/qc.py (call explainer checks)
  scripts/rawcut/cli.py (words, studio-preview, sync-check)
  scripts/rawcut/tools.py (remotion capability)
  schemas/plan.schema.json, schemas/timeline.schema.json
  setup.sh, requirements.txt, SKILL.md, workflows/motion-graphics.md,
  adapters/remotion/README.md, BUILD_STATUS.md, CHANGELOG.md, .gitignore
```

Test markers: `remotion` marks tests that need the Node toolchain. They are skipped with a reason when
`remotion_available()` is False. `integration` follows the existing meaning.

---

### Task 1: Remotion project, Python adapter, setup and doctor

**Files:**
- Create: `rawcut/remotion/*` (scaffold: `Root.tsx` registers `Explainer`, which for now draws only the theme
  background color from props)
- Create: `scripts/rawcut/explainer/__init__.py`, `scripts/rawcut/explainer/remotion.py`
- Modify:
  - `setup.sh`: new `--remotion` flag. It asks y/N before downloading, runs `npm ci` in `remotion/`,
    `npx remotion browser ensure`, and copies `assets/fonts/**` to `remotion/public/fonts/`.
  - `scripts/rawcut/tools.py:210`: real probe. `remotion` is available when `node` ≥ 20 is present and
    `remotion/node_modules/.bin/remotion` exists.
  - `pytest.ini`: add the `remotion` marker.
  - `.gitignore`: `remotion/node_modules`, `remotion/public/fonts`, `remotion/out`.
  - `adapters/remotion/README.md`: status, the individual-use license note, the commands.
- Test: `tests/test_explainer_render.py`

**Interfaces:**
- Produces:
  - `remotion_available() -> bool`
  - `remotion_version() -> str | None`
  - `render_video(props: dict, out: Path, *, fps: Fraction, frames: int, width: int, height: int,
    scale: float = 1.0, codec: str = "h264", crf: int = 16, timeout: float = 3600) -> dict`.
    Returns `{"file", "frames", "seconds", "remotion_version"}`.
  - `render_still(props: dict, out: Path, *, frame: int, composition: str = "Explainer", scale: float = 1.0) -> Path`
  - `studio_command(props_file: Path) -> list[str]`
  - `REMOTION_DIR: Path`
- Errors: `StudioError("E_TOOL_MISSING", …, hint="run setup.sh --remotion")` when unavailable;
  `StudioError(E_RENDER, …, details={"log": tail})` on a non-zero exit.
- Props are passed by writing a JSON file and using `--props=<file>`. Duration, fps and size are set through
  `calculateMetadata` from props keys `durationInFrames`, `fps`, `width`, `height`.

- [ ] **Step 1: Ask the user to approve the Remotion and Chrome download, then run `./setup.sh --remotion`.**
  Pin `remotion`, `@remotion/cli` and `@remotion/renderer` to one exact 4.x version in `package.json`. Commit the
  lockfile. Expected: `bin/rawcut doctor` shows `OK remotion <version>`.
- [ ] **Step 2: Write the failing tests.**

```python
pytestmark = [pytest.mark.remotion, pytest.mark.skipif(not remotion_available(), reason="remotion not installed")]

def test_render_two_seconds(tmp_path):
    r = render_video({"theme": "mono-dot", "scenes": [], "captions": [], "durationInFrames": 60, "fps": 30,
                      "width": 1080, "height": 1920}, tmp_path / "a.mp4",
                     fps=Fraction(30), frames=60, width=1080, height=1920, scale=0.5)
    p = probe(tmp_path / "a.mp4")
    assert p["video"]["width"] == 540 and p["video"]["height"] == 960
    assert p["video"]["frames"] == 60

def test_render_is_deterministic(tmp_path):
    # render the same props twice; per-frame md5 (ffmpeg -f framemd5) must match exactly
    ...
    assert framemd5(a) == framemd5(b)
```

- [ ] **Step 3: Run `bin/rawcut-test tests/test_explainer_render.py -v`.** Expected: FAIL (import error).
- [ ] **Step 4: Implement `remotion.py` and the scaffold.** Use `proc.run` with `cwd=REMOTION_DIR` and pass the
  ffmpeg-full binary via `--ffmpeg-executable` if Remotion needs it. Then run the tests. Expected: 2 passed.
- [ ] **Step 5: Commit** `feat(explainer): remotion adapter + scaffold`.

---

### Task 2: Roman word list (transliteration, glossary, corrections)

**Files:**
- Create: `scripts/rawcut/explainer/words.py`, `config/hinglish_glossary.yaml`
- Modify:
  - `requirements.txt`: `indic-transliteration>=2.3`
  - `cli.py`: `words -p P [--asset A] [--fix "OLD@T=NEW"]...`. It prints the indexed Roman words with times and
    low-confidence flags, and `--fix` stores corrections.
- Test: `tests/test_explainer_unit.py`

**Interfaces:**
- Consumes: `transcribe.load_transcript(ws, project, asset_id)`, `transcribe.all_words(tr)` (words have
  `word, start, end, probability`).
- Produces:
  - `@dataclass Word: i: int, text: str, roman: str, norm: str, start: float, end: float, prob: float`
  - `to_roman(token: str, glossary: dict[str, str]) -> str`
  - `norm(s: str) -> str`: lowercase, strips punctuation and quotes, NFC
  - `load_glossary(ws) -> dict`: skill glossary merged with workspace `03_MISC_ASSETS/glossary.yaml` if present
  - `word_list(ws, project, asset_id) -> list[Word]`: applies the glossary, then corrections
  - `add_correction(ws, project, asset_id, old: str, at: float, new: str) -> None`
- Corrections are stored at `.studio/projects/P/explainer/word_fixes.yaml` as
  `[{asset, old_norm, at, new}]`. They match by `old_norm` plus the nearest word start within ±0.5 s, **never by
  index**.
- Romanization: if the token contains Devanagari, check the glossary on the Devanagari form first. Otherwise use
  ITRANS via `indic_transliteration.sanscript`, then lowercase and apply, in order:
  `aa→a, ii→i, uu→u, ~n/M/.n→n, .h→"", ee→e`. Latin tokens pass through.

- [ ] **Step 1: Write the failing tests.**

```python
G = {"डेटाबेस": "database", "सर्वर": "server"}
def test_roman_basic():
    assert to_roman("है", G) == "hai"
    assert to_roman("ये", G) == "ye"
    assert to_roman("नहीं", G) == "nahin"
    assert to_roman("डेटाबेस", G) == "database"
    assert to_roman("API", G) == "API"
def test_norm():
    assert norm("Database,") == "database" and norm("“race”") == "race"
def test_corrections_survive_reindexing(ws_with_transcript):
    add_correction(ws, P, A, old="detabes", at=2.10, new="database")
    # simulate re-transcription inserting an extra word before it (indices shift by 1, time shifts 0.08 s)
    ...
    assert [w.roman for w in word_list(ws, P, A) if abs(w.start - 2.18) < 0.01] == ["database"]
def test_low_confidence_flagged(): ...  # prob < 0.5 → listed by `words` output
```

- [ ] **Step 2: Run** `bin/rawcut-test tests/test_explainer_unit.py -k roman or norm or correction -v`.
  Expected: FAIL.
- [ ] **Step 3: Implement `words.py`, the glossary seed and the CLI.** Seed at least 60 common tech terms (database,
  server, cache, API, request, response, queue, load balancer, latency, …) with their usual Devanagari ASR
  spellings. Run the tests. Expected: PASS.
- [ ] **Step 4: Commit** `feat(explainer): roman hinglish word list + corrections`.

---

### Task 3: Explainer schema, anchor resolution, compile into timeline

**Files:**
- Create:
  - `schemas/explainer.schema.json`
  - `scripts/rawcut/explainer/anchors.py`, `scripts/rawcut/explainer/compile.py`, `scripts/rawcut/explainer/brand.py`
  - `templates/brand/brand.yaml`
  - `templates/plans/explainer_template.yaml`
- Modify:
  - `schemas/plan.schema.json`: optional `explainer` → `$ref` to the explainer schema
  - `schemas/timeline.schema.json`: V1 clip `type: "explainer"` with `props`
  - `scripts/rawcut/plan.py`: in `Compiler.compile`, when `plan["explainer"]` exists, V1 = one explainer clip.
    `_compile_v1` is not used, and the `video:` key is rejected alongside `explainer:`.
- Test: `tests/test_explainer_unit.py`

**Explainer section (schema):**

```yaml
explainer:
  series: default            # key in brand.yaml series; theme comes from the series unless overridden
  theme: neon-hud            # optional override: mono-dot | neon-hud
  episode: 12
  voice: vo_take1            # asset ref of the VO; must also be in audio.voiceover
  tail: 1.0                  # seconds after last word (default 1.0)
  captions: {style: karaoke, position: bottom}   # or {style: none}
  scenes:
    - id: s1
      on: "word:race condition"          # scene start; first scene defaults to 0
      title: "Race condition"
      state: problem                      # neutral | problem | solution  (default neutral)
      elements:
        - id: db
          type: diagram                   # component name, see Tasks 5–7
          props: {...}
          slot: center                    # top | center | bottom | full | {x,y,w,h} normalized
          in: "word:database"             # default: scene start
          out: "s1.end"                   # default: scene end
          enter: rise                     # none | fade | rise | pop | draw | type   (default per component)
          exit: fade
          source: "SAP Q2 FY27 report"    # required for data components unless illustrative: true
```

**Interfaces:**
- Consumes: `words.word_list`, `transcribe.load_transcript`, `timeline.sec_to_frames`.
- Produces:
  - `resolve(spec: str | float | int, *, words: list[Word], fps: Fraction, known: dict[str, tuple[int, int]]) -> int`
    (frame). Accepted forms:
    - `"word:<text>"`, `"word:<multi word phrase>"`, `"word:<text>#<n>"` (1-based)
    - seconds (number or `"mm:ss.ms"`)
    - `"<id>.start|.end[+/-sec]"` for scene or element ids already resolved
  - `load_brand(ws) -> dict`: workspace `03_MISC_ASSETS/brand.yaml`, or the template with placeholders
  - `compile_explainer(section: dict, words: list[Word], *, fps: Fraction, W: int, H: int, brand: dict,
    voice_frames: int) -> dict`. Returns the props dict with these keys:
    - `theme`, `series {name, handle, episode}`, `fps`, `width`, `height`, `durationInFrames`
    - `scenes[{id, from, to, title, state, elements[{id, type, props, box{x,y,w,h}, inF, outF, enter, exit}]}]`
    - `captions[{text, inF, outF}]`
    - `illustrative_labels`
- Matching rules:
  - A phrase matches consecutive `Word.norm` values. A word's frame is `round(start * fps)`.
  - A word occurring more than once without `#n` → `StudioError(E_VALIDATION)` whose message lists every
    occurrence as `#n @ mm:ss.ms`.
  - A word not found → error with the 3 closest norms (difflib).
- Slots map to normalized boxes inside the platform safe area from `config.platform("instagram_reels")`.
  `bottom` sits above the caption band when captions are on.

- [ ] **Step 1: Write the failing tests** (synthetic `Word` lists, fps 30).

```python
def test_word_anchor_frame():
    assert resolve("word:database", words=W, fps=F30, known={}) == round(2.18 * 30)
def test_phrase_anchor(): assert resolve("word:race condition", ...) == round(1.00 * 30)
def test_ambiguous_word_anchor_lists_occurrences():
    with pytest.raises(StudioError) as e: resolve("word:cache", ...)   # said at 3.0 and 7.5
    assert "#1 @ 00:03.000" in e.value.message and "#2 @ 00:07.500" in e.value.message
def test_nth_occurrence(): assert resolve("word:cache#2", ...) == 225
def test_missing_word_suggests(): ...  # "databse" → message contains "database"
def test_out_before_in_and_past_end_rejected(): ...  # in > out → error naming element id; in ≥ durationInFrames → error
def test_scene_bounds_and_defaults():
    p = compile_explainer(SECTION, W, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert p["scenes"][0]["from"] == 0 and p["scenes"][0]["to"] == p["scenes"][1]["from"]
    assert p["durationInFrames"] == 300 + 30
    assert p["series"]["name"] == "YOUR SERIES"
def test_captions_roman_karaoke(): ...  # every Word appears once in captions, roman text, inF == round(start*30)
def test_data_component_requires_source_or_illustrative(): ...
def test_plan_with_explainer_builds_timeline(ws_vo_project):
    r = ops.build(ws, P, "plans/explainer.yaml", cfg)
    tl = load_timeline(...)[1]
    assert [c["type"] for c in tl["tracks"]["video"]] == ["explainer"]
    assert tl["tracks"]["audio"][0]["role"] == "voiceover"
```

- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement the schema, `anchors.py`, `brand.py`, `compile.py` and the `plan.py` hook.** Store
  `props` on the V1 clip. Captions for SRT export come from the same Roman words through the existing
  `captions.build_cues`, so `deliver` still writes SRT/VTT. Run the tests. Expected: PASS.
- [ ] **Step 4: Commit** `feat(explainer): schema, word anchors, compile to timeline`.

---

### Task 4: Render integration (segment type `explainer`, caching, preview)

**Files:**
- Modify:
  - `scripts/rawcut/render.py`: `segment()` branch for `clip["type"] == "explainer"`. It calls
    `remotion.render_video` with `scale = 0.5` when previewing, else `1.0`.
    - Cache key = `sha256_obj({props, lockfile_sha, scale, fps})`.
    - Write to `<key>.part.mp4`, then rename to `<key>.mp4` only on success.
    - Delete the `.part` file on any error.
  - The graphics pipe: skip it when the V1 clip is an explainer. Captions are drawn by Remotion.
- Test: `tests/test_explainer_render.py`

**Interfaces:**
- Consumes: `remotion.render_video` (Task 1), clip `props` (Task 3).
- Produces: none new. The existing `ops.render`/`review`/`deliver` work unchanged on explainer versions.

- [ ] **Step 1: Write the failing tests.** The fixture project's VO is made with `fixtures.speech()`:
  "ye classic race condition hai, database pe do orders". The plan has 2 scenes and an element `db` with
  `in: "word:database"` and `enter: none`.

```python
def test_explainer_preview_end_to_end(vo_ws):
    build(...); r = ops.render(ws, P, "latest", cfg, preview=True)
    m = measure(out)           # existing audio.measure
    assert abs(m["integrated"] - (-14.0)) <= 1.0
    assert abs(duration(out) - (vo_dur + 1.0)) < 0.05
def test_word_synced_element_within_one_frame(vo_ws):
    f = props_element_inF("db")
    a, b, c = frames_at(out, [f - 2, f - 1, f + 1])    # extracted by exact frame index
    assert region_diff(a, b) < 1.0 and region_diff(b, c) > 8.0   # element absent at f-1, present by f+1
def test_rerender_hits_cache(vo_ws): ...  # second render: report["segments"][0]["cache_hit"] is True
def test_failed_render_leaves_no_cache(vo_ws, monkeypatch):
    monkeypatch.setattr(remotion, "REMOTION_DIR", tmp_path / "missing")
    with pytest.raises(StudioError): ops.render(...)
    assert not list(seg_dir.glob("*.mp4")) and not list(seg_dir.glob("*.part.mp4"))
```

- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement the `render.py` branch.** Then run all tests: `bin/rawcut-test`. Expected: all previous
  27 tests plus the new ones pass.
- [ ] **Step 4: Measure** the render time of a 60 s fixture explainer at full scale. Note the seconds in the
  commit message (it goes into BUILD_STATUS in Task 9).
- [ ] **Step 5: Commit** `feat(explainer): render via remotion with segment cache`.

---

### Task 5: Themes, series frame, scene title, karaoke captions

**Files:**
- Create:
  - `remotion/src/themes/{index,monoDot,neonHud}.ts`, `remotion/src/timing.ts`
  - `remotion/src/components/{SeriesFrame,SceneTitle,Captions,StateBackdrop}.tsx`
  - `remotion/src/fonts.ts` (`@font-face` from `staticFile("fonts/...")`, awaited with `delayRender`)
  - One OFL mono font, added to `assets/fonts/JetBrainsMono/` with its `OFL.txt` (ask before downloading)
- Modify: `remotion/src/Explainer.tsx`, `remotion/src/Root.tsx` (add the `Gallery` composition, which renders one
  component per 30-frame block from a props list)

**Interfaces:**
- Produces:
  - `Theme = { bg, fg, muted, accent, problem, solution, glow: number, radius: number,
    fonts: {display, body, mono, devanagari}, dotIcons: boolean }`
  - `timing.ts`:
    - `progress(frame, inF, outF, enter, exit, fps) -> {visible: boolean, tIn: 0..1, tOut: 0..1}`
    - entrance length 10 frames at 30 fps, scaled by fps; `enter: "none"` gives `tIn = 1` at `inF` exactly
  - Element component contract, used by Tasks 6–7: every component receives
    `{props, theme, box: {x,y,w,h}, tIn, tOut, frame}` and draws only inside `box`.
- Theme look targets (from spec references, original values):
  - `mono-dot`: bg `#000`, fg `#F2F2F2`, accent `#3B82F6`, display Inter, body Inter, mono JetBrains Mono,
    glow 0.
  - `neon-hud`: bg `#07130D` with a radial vignette, fg `#E8FFF1`, accent `#39FF88`, problem `#FF3B4E`,
    solution `#39FF88`, display Space Grotesk bold, glow 0.6.
  - Devanagari fallback for both: Mukta.
- Karaoke: show the current caption cue (≤ 32 chars, ≤ 2 lines, built in Task 3). The spoken word is `fg`; words
  not yet spoken are `muted` at 45% opacity.

- [ ] **Step 1: Write the failing test.** `test_gallery_stills_render` renders a `Gallery` still for each theme and
  asserts the files exist and are non-uniform (pixel std > 5). `test_devanagari_falls_back_without_tofu` renders a
  SceneTitle "धीरे चलो" in `mono-dot` and checks it with `motion.fonts` glyph coverage. Mukta must cover every
  codepoint, and the still must have non-background pixels in the title box.
- [ ] **Step 2: Run the test.** Expected: FAIL.
- [ ] **Step 3: Implement the themes, timing and the four components.** Run the tests. Expected: PASS.
- [ ] **Step 4: Visual check.** Render stills at frames for: a scene title entering, at rest, mid-karaoke, and a
  problem-state backdrop. Use `render_still`, for both themes. **View them with the Read tool** next to
  `scratchpad/refs/sys_design_101_5.jpg` and `engineeringdigest_1.jpg`. Fix anything that looks templated, or
  that sits outside the safe area or crowds the caption band. Record what was seen in the task report.
- [ ] **Step 5: Commit** `feat(explainer): themes, series frame, karaoke captions`.

---

### Task 6: Component kit A — title, code, UI mocks

**Files:**
- Create: `remotion/src/components/{TitleCard,CodeCard,Phone,BrowserWindow,ChatBubble,Notification,FormMock,ListMock,SocialCard,Terminal}.tsx`
- Modify: `schemas/explainer.schema.json` (a props schema per type), `remotion/src/components/index.ts` (registry `type → component`)

**Interfaces:**
- Consumes: the Task 5 contract and `Theme`.
- Props (schema-enforced, minimal):
  - `title_card {text, sub?}`: giant glow text, auto-fit to the box width
  - `code_card {code, lang?: "sql"|"js"|"py"|"text", highlight_lines?: int[]}`: a hand-rolled tokenizer for
    keywords, strings and numbers (no new dependency)
  - `phone {screen: <nested element>}`
  - `browser {url, children: <nested element[]>}`
  - `chat {messages: [{from: "me"|"them", text}]}`: messages appear one by one across the visible span, or at
    `at:` anchors when given
  - `notification {app, title, body}`
  - `form {title, fields:[{label, value, secret?}], button}`
  - `list {title, items:[{icon?, text, sub?}]}`
  - `social_card {name, handle, text, date, source?|illustrative}`: generic avatar; no real logos unless
    `logo: true`
  - `terminal {lines: string[]}`: typed out with `enter: type`
- Nested children use the same element contract, with boxes relative to the parent.

- [ ] **Step 1: Write the failing tests.** `test_component_examples_validate` loads
  `templates/plans/explainer_template.yaml`. It must contain one example of every type from Tasks 5–7, and every
  example must pass the schema. `test_gallery_renders_all_types` renders one Gallery still per type, and each must
  be non-uniform.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement the components and add the template examples.** Run the tests. Expected: PASS.
- [ ] **Step 4: Visual check** of every component at rest in both themes, next to the reference grids. Fix and
  re-check.
- [ ] **Step 5: Commit** `feat(explainer): title, code and UI mock components`.

---

### Task 7: Component kit B — diagrams, dot icons, world map, data, end card

**Files:**
- Create:
  - `remotion/src/components/{Diagram,DotIcon,DotMap,Counter,BarChart,LineChart,EndCard}.tsx`
  - `remotion/scripts/build-assets.mjs`: generates `src/icons/*.json` from Lucide (ISC) SVG paths for the spec's
    icon list, and `src/data/worldDots.json` (a dot grid sampled from Natural Earth 110m land, public domain).
    Both outputs are committed. Ask before downloading the sources.
  - `rawcut/assets/LICENSES.md` entries
- Modify: schema and registry as in Task 6.

**Interfaces:**
- Props:
  - `icon {name, label?}` where `name` is one of `router, laptop, phone, server, database, cloud, user, lock,
    globe, firewall, cache, queue, api, mail, bell, cart`. Rendered as a dot-matrix: path rasterized to a
    deterministic grid of circles, with dot pitch from the theme.
  - `diagram`:
    - `nodes: [{id, icon?, label, at: [col,row], state?}]` on a 3×5 grid inside the box
    - `edges: [{from, to, label?, packets?: int, at?: anchor}]`
    - Elements build in order unless anchored. Edges draw on; packets flow along the edge path on a loop period
      of 30 frames.
  - `map {highlight: [{lon, lat, label}]}`: dots light up around each highlight
  - `counter {from, to, prefix?, suffix?, source?|illustrative}`
  - `bar_chart {items:[{label, value}], unit?, source?|illustrative}`
  - `line_chart {points:[{x, y}], unit?, source?|illustrative}`
  - `end_card {line, cta: "Follow"}`: uses the brand handle
- Per-node and per-edge anchors resolve in `compile.py`. Extend `compile_explainer` to resolve `at` inside
  `diagram.nodes[]`, `diagram.edges[]` and `chat.messages[]` into `inF`.
- Data components without `source` render a small "illustrative" label. `compile.py` adds it to
  `illustrative_labels`.

- [ ] **Step 1: Write the failing tests.**
  - `test_nested_anchors_resolve`: a diagram node with `at: "word:database"` gets `inF == round(2.18*30)`.
  - `test_illustrative_label_added`
  - `test_icon_set_complete`: all 16 icon JSON files exist and are non-empty.
  - `test_gallery_renders_all_types` covers the new types.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement the asset script, components and nested anchors.** Run the tests. Expected: PASS.
- [ ] **Step 4: Visual check:** a race-condition diagram built step by step in `neon-hud`, and a Wi-Fi-style flow
  in `mono-dot`, next to the reference grids. Iterate until it reads as premium, not templated.
- [ ] **Step 5: Commit** `feat(explainer): diagrams, dot icons, map, charts, end card`.

---

### Task 8: Explainer QC, sync measurement, chat preview command

**Files:**
- Create: `scripts/rawcut/explainer/qc.py`, `scripts/rawcut/explainer/sync.py`
- Modify:
  - `scripts/rawcut/qc.py`: run the explainer checks when V1 is an explainer, appending to `Checks` with the
    existing PASS/WARN/FAIL semantics
  - `cli.py`: add `sync-check -p P [--asset A]` and `studio-preview -p P [--version N] [--dry-run]`

**Interfaces:**
- Produces:
  - `explainer_checks(props: dict, cfg: dict) -> list[{"id", "status", "message"}]`, with these checks:
    - `X01_safe_area`: every element box is inside the platform safe area
    - `X02_text_size`: rendered text ≥ 42 px at 1080 width, computed from component font-size tokens × box
    - `X03_hold_time`: text visible ≥ `max(1.0, words/3.2 + 0.5)` s
    - `X04_caption_overlap`: no element box intersects the caption band when captions are on
    - `X05_glyphs`: all strings are covered by the theme fonts or Mukta
    - `X06_illustrative`: lists the labels, as INFO
  - `measure_sync(audio: Path, words: list[Word]) -> {"median_ms", "p90_ms", "n", "per_word": [...]}`: for each
    word, the energy-onset time (10 ms RMS frames, rise > 6 dB over the preceding 50 ms) within ±250 ms of
    `start`, minus `start`. Words without an onset are excluded and counted.
  - `studio-preview` writes `remotion/public/props/<project>_v<NNN>.json`, then prints and (unless `--dry-run`)
    starts `studio_command(...)` in the background, printing the local URL.

- [ ] **Step 1: Write the failing tests.**
  - `test_qc_flags_box_outside_safe_area`
  - `test_qc_hold_time`
  - `test_qc_caption_overlap`
  - `test_measure_sync_on_fixture`: synthetic VO from `say`; assert `n ≥ 5` and `median_ms` is a number
  - `test_studio_preview_dry_run_writes_props`
  - `test_revise_explainer_roundtrip`: `ops.revise(…, instruction="db earlier")` writes `plans/draft.yaml`
    containing the `explainer:` section. Changing one element's `in` and building gives v2 with `parent == 1`,
    and the diff's `changed_sections` names V1.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.** Run the tests. Expected: PASS. Then run the full suite: `bin/rawcut-test`, all pass.
- [ ] **Step 4: Commit** `feat(explainer): QC checks, sync-check, studio-preview`.

---

### Task 9: Workflow docs, skill routing, status

**Files:**
- Create: `workflows/explainer.md`. It covers the voice-first flow:
  1. `ingest`, then `analyze --transcribe` (language `hi`, model ≥ `small`)
  2. `words`, fixing words where needed
  3. Claude writes `plans/draft.yaml` from the template, with `knowledge_applied` and `note:` on choices
  4. `build`, then `render --preview`, `review` with frame viewing, `revise` for chat changes
  5. `studio-preview` for scrubbing, then final `render`, `deliver`

  It also covers: the placeholder `say` draft rule (disclosed, re-time when the real VO arrives), the data and
  logo rules, and the brand.yaml location.
- Modify:
  - `SKILL.md`: a routing row "Faceless explainer / animated tech reel → `workflows/explainer.md`"
  - `workflows/motion-graphics.md`: a pointer
  - `BUILD_STATUS.md`: a capability row with test evidence, plus the 60 s render time from Task 4
  - `CHANGELOG.md`: 0.2.0

- [ ] **Step 1: Write the docs.** Run `bin/rawcut doctor`. Expected: remotion shown as tested.
- [ ] **Step 2: Commit** `docs(explainer): workflow, routing, status`.

---

### Task 10: Acceptance with the user's real voiceover (needs the user)

- [ ] **Step 1: Ask the user for one recorded Hinglish VO (30–120 s) and a one-line topic.** Create a project,
  `ingest`, and run `analyze --transcribe`.
- [ ] **Step 2: Run `sync-check`.**
  - If `p90_ms` ≤ 67 ms (2 frames at 30 fps): record the numbers in BUILD_STATUS and continue.
  - If it is larger: stop and write a follow-up plan for a local forced aligner (an isolated worker like
    `transcribe._run_worker`, whose timings replace whisper's word times). Tell the user the measured numbers.
- [ ] **Step 3: Produce the explainer through the golden path.**
  - Review the overview and event frames next to the reference grids, and record the rubric.
  - Deliver a preview, then a final once the user is happy.
  - Never approve on the user's behalf.
- [ ] **Step 4: Record** the user's side-by-side verdict and any feedback with `learn feedback`. Update
  BUILD_STATUS with the measured sync error and the render time.
