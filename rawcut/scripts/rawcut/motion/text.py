"""Text shaping, layout and rendering.

- Grapheme-cluster segmentation that never splits Devanagari conjuncts/matras.
- Per-cluster font fallback chain with cmap verification (missing glyphs reported).
- Greedy + balanced line breaking, tracking (Latin only; never letterspace Devanagari),
  leading, stroke, soft shadow.
- Rendering into RGBA sprites, whole-block or per line/word/cluster "pieces" for animation.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

import math
import unicodedata
from dataclasses import dataclass, field, replace

from PIL import Image, ImageDraw, ImageFilter

from .fonts import Face, get_font, has_devanagari, missing_chars, registry, script_of

DEVA_FALLBACK = ["Noto Sans Devanagari", "Mukta", "Kohinoor Devanagari", "Arial Unicode"]
LATIN_FALLBACK = ["Inter", "Noto Sans Devanagari", "Apple Symbols", "Arial Unicode"]

Color = tuple  # RGBA


def parse_color(c, alpha: float | None = None) -> tuple:
    if isinstance(c, (list, tuple)):
        t = tuple(int(x) for x in c)
        t = t if len(t) == 4 else (*t[:3], 255)
    else:
        s = str(c).strip().lstrip("#")
        if len(s) in (3, 4):
            s = "".join(ch * 2 for ch in s)
        if len(s) == 6:
            s += "ff"
        if len(s) != 8:
            raise ValueError(f"bad color {c!r}")
        t = tuple(int(s[i:i + 2], 16) for i in (0, 2, 4, 6))
    if alpha is not None:
        t = (*t[:3], int(round(t[3] * alpha)))
    return t


@dataclass
class TextStyle:
    family: str = "Inter"
    weight: int = 400
    size: float = 64.0
    color: Color = (255, 255, 255, 255)
    italic: bool = False
    tracking: float = 0.0          # em
    leading: float = 1.15
    case: str | None = None        # upper | lower | title
    stroke: float = 0.0
    stroke_color: Color = (0, 0, 0, 255)
    shadow: dict | None = None     # {dx, dy, blur, color}
    align: str = "left"
    deva_family: str | None = None
    fallbacks: tuple = ()
    features: tuple | None = None  # OpenType features e.g. ("ss01",)


def clusters(text: str) -> list[str]:
    """Approximate extended grapheme clusters (sufficient for Latin + Indic + emoji ZWJ)."""
    out: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        join = False
        if out:
            prev = out[-1]
            if cat in ("Mn", "Mc", "Me") or ch in ("‍", "‌", "️", "︎"):
                join = True
            elif prev.endswith("्") or prev.endswith("‍"):  # virama / ZWJ joins next consonant
                join = True
        if join:
            out[-1] += ch
        else:
            out.append(ch)
    return out


def apply_case(text: str, case: str | None) -> str:
    if case == "upper":
        return text.upper()
    if case == "lower":
        return text.lower()
    if case == "title":
        return " ".join(w[:1].upper() + w[1:] for w in text.split(" "))
    return text


@dataclass
class Run:
    text: str
    face: Face
    family: str
    x: float = 0.0          # relative to word origin
    width: float = 0.0
    deva: bool = False


@dataclass
class Word:
    text: str
    runs: list[Run]
    width: float
    x: float = 0.0          # relative to line origin
    line: int = 0
    index: int = 0
    missing: list[str] = field(default_factory=list)


@dataclass
class Layout:
    words: list[Word]
    lines: list[list[int]]          # word indices per line
    line_widths: list[float]
    width: float
    height: float
    line_height: float
    ascent: float
    style: TextStyle
    space: float
    missing: list[str]
    warnings: list[str]

    def word_box(self, i: int) -> tuple[float, float, float, float]:
        w = self.words[i]
        lx = self.line_x(w.line)
        return (lx + w.x, w.line * self.line_height, w.width, self.line_height)

    def line_x(self, li: int) -> float:
        lw = self.line_widths[li]
        if self.style.align == "center":
            return (self.width - lw) / 2
        if self.style.align == "right":
            return self.width - lw
        return 0.0

    def baseline(self, li: int) -> float:
        return li * self.line_height + self.ascent


class Shaper:
    def __init__(self, style: TextStyle):
        self.style = style
        self.reg = registry()
        deva_pref = [style.deva_family] if style.deva_family else []
        self.chain_deva = [f for f in deva_pref + DEVA_FALLBACK if f in self.reg.families]
        self.chain_latin = [f for f in [style.family, *style.fallbacks, *LATIN_FALLBACK] if f in self.reg.families]
        self._face_cache: dict[str, tuple[str, Face, bool]] = {}

    def face_for(self, cl: str) -> tuple[str, Face, bool]:
        """Pick the first family in the chain whose cmap covers the whole cluster."""
        if cl in self._face_cache:
            return self._face_cache[cl]
        deva = any(script_of(c) == "devanagari" for c in cl)
        chain = self.chain_deva + self.chain_latin if deva else self.chain_latin
        st = self.style
        for fam in chain:
            face = self.reg.pick_face(fam, st.weight, st.italic and not deva)
            if not missing_chars(face, cl):
                res = (fam, face, deva)
                self._face_cache[cl] = res
                return res
        fam = chain[0] if chain else st.family
        res = (fam, self.reg.pick_face(fam, st.weight, st.italic), deva)
        self._face_cache[cl] = res
        return res

    def font(self, fam: str, deva: bool):
        st = self.style
        f, _face = get_font(fam, st.size, st.weight, st.italic and not deva)
        return f

    def measure(self, run: Run) -> float:
        f = self.font(run.family, run.deva)
        lang = "hi" if run.deva else None
        if self.style.tracking and not run.deva:
            cls = clusters(run.text)
            return sum(f.getlength(c) for c in cls) + self.style.tracking * self.style.size * len(cls)
        try:
            return f.getlength(run.text, language=lang, features=list(self.style.features) if self.style.features else None)
        except (TypeError, KeyError, OSError):
            return f.getlength(run.text)

    def shape_word(self, text: str) -> Word:
        runs: list[Run] = []
        missing: list[str] = []
        for cl in clusters(text):
            fam, face, deva = self.face_for(cl)
            miss = missing_chars(face, cl)
            if miss:
                missing.extend(miss)
            if runs and runs[-1].family == fam and runs[-1].deva == deva:
                runs[-1].text += cl
            else:
                runs.append(Run(cl, face, fam, deva=deva))
        x = 0.0
        for r in runs:
            r.x = x
            r.width = self.measure(r)
            x += r.width
        return Word(text, runs, x, missing=missing)


def layout_text(text: str, style: TextStyle, max_width: float | None = None, balance: bool = True) -> Layout:
    text = apply_case(text, style.case)
    if has_devanagari(text) and style.leading < 1.3:
        style = replace(style, leading=1.32)
    sh = Shaper(style)
    space_font = sh.font(sh.chain_latin[0] if sh.chain_latin else style.family, False)
    space = space_font.getlength(" ") + (style.tracking * style.size if style.tracking else 0)
    paragraphs = text.split("\n")
    words: list[Word] = []
    para_breaks: list[int] = []
    for pi, para in enumerate(paragraphs):
        for wtxt in para.split():
            words.append(sh.shape_word(wtxt))
        para_breaks.append(len(words))

    def break_lines(maxw: float | None) -> list[list[int]]:
        lines: list[list[int]] = []
        start = 0
        for end in para_breaks:
            cur: list[int] = []
            cw = 0.0
            for i in range(start, end):
                ww = words[i].width
                add = ww if not cur else space + ww
                if cur and maxw is not None and cw + add > maxw:
                    lines.append(cur)
                    cur, cw = [i], ww
                else:
                    cur.append(i)
                    cw += add
            lines.append(cur)
            start = end
        return lines

    def widths(lines):
        return [sum(words[i].width for i in ln) + space * max(0, len(ln) - 1) for ln in lines]

    lines = break_lines(max_width)
    if balance and max_width and len(lines) > 1 and len(paragraphs) == 1:
        n = len(lines)
        lo, hi = max(w.width for w in words), max_width
        for _ in range(16):
            mid = (lo + hi) / 2
            if len(break_lines(mid)) <= n:
                hi = mid
            else:
                lo = mid
        cand = break_lines(hi)
        if len(cand) == n:
            lines = cand
    lw = widths(lines)
    for li, ln in enumerate(lines):
        x = 0.0
        for i in ln:
            words[i].x = x
            words[i].line = li
            x += words[i].width + space
    for i, w in enumerate(words):
        w.index = i
    f0 = sh.font(sh.chain_latin[0] if sh.chain_latin else style.family, False)
    asc, desc = f0.getmetrics()
    line_h = style.size * style.leading
    ascent = (line_h - (asc + desc)) / 2 + asc
    warnings = []
    width = max(lw) if lw else 0.0
    if max_width and width > max_width + 0.5:
        warnings.append(f"text overflows max width ({width:.0f}px > {max_width:.0f}px): a single word is too long")
    missing = sorted({m for w in words for m in w.missing})
    if missing:
        warnings.append(f"missing glyphs: {''.join(missing)!r} (no installed font covers them)")
    return Layout(words, lines, lw, width, line_h * len(lines), line_h, ascent, style, space, missing, warnings)


def fit_text(text: str, style: TextStyle, max_width: float, max_height: float | None = None,
             min_size: float = 18.0, balance: bool = True) -> Layout:
    """Shrink font size (never below min_size) until the layout fits."""
    st = style
    for _ in range(40):
        lay = layout_text(text, st, max_width, balance)
        if lay.width <= max_width + 0.5 and (max_height is None or lay.height <= max_height + 0.5):
            return lay
        if st.size * 0.94 < min_size:
            lay.warnings.append(f"text could not fit at minimum size {min_size:.0f}px")
            return lay
        st = replace(st, size=st.size * 0.94)
    return lay


# ------------------------------------------------------------------ rendering
def _pad_for(style: TextStyle) -> int:
    pad = int(math.ceil(style.size * 0.5 + style.stroke * 2))
    if style.shadow:
        pad += int(abs(style.shadow.get("dy", 0)) + abs(style.shadow.get("dx", 0)) + style.shadow.get("blur", 0) * 2)
    return pad


_drawn_fonts: ContextVar[set | None] = ContextVar("drawn_fonts", default=None)


@contextmanager
def record_fonts(paths: set):
    """Collect actual rasterized faces, including per-cluster fallbacks, for this render only."""
    token = _drawn_fonts.set(paths)
    try:
        yield
    finally:
        _drawn_fonts.reset(token)


def _draw_run(draw: ImageDraw.ImageDraw, sh: Shaper, run: Run, x: float, baseline: float, color, style: TextStyle):
    paths = _drawn_fonts.get()
    if paths is not None:
        paths.add(run.face.path)
    f = sh.font(run.family, run.deva)
    kw = {}
    if style.stroke:
        kw["stroke_width"] = int(round(style.stroke))
        kw["stroke_fill"] = tuple(style.stroke_color)
    lang = "hi" if run.deva else None
    if style.tracking and not run.deva:
        cx = x
        for cl in clusters(run.text):
            draw.text((cx, baseline), cl, font=f, fill=color, anchor="ls", **kw)
            cx += f.getlength(cl) + style.tracking * style.size
        return
    try:
        draw.text((x, baseline), run.text, font=f, fill=color, anchor="ls", language=lang,
                  features=list(style.features) if style.features else None, **kw)
    except (TypeError, KeyError):
        draw.text((x, baseline), run.text, font=f, fill=color, anchor="ls", **kw)


def _with_shadow(img: Image.Image, style: TextStyle) -> Image.Image:
    if not style.shadow:
        return img
    s = style.shadow
    col = parse_color(s.get("color", (0, 0, 0, 150)))
    alpha = img.getchannel("A")
    blur = s.get("blur", 8)
    if blur:
        alpha = alpha.filter(ImageFilter.GaussianBlur(blur))
    alpha = alpha.point(lambda v: v * col[3] // 255)
    shadow = Image.new("RGBA", img.size, (*col[:3], 0))
    shadow.putalpha(alpha)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dx, dy = int(s.get("dx", 0)), int(s.get("dy", 0))
    src = (max(0, -dx), max(0, -dy), img.width - max(0, dx), img.height - max(0, dy))
    if src[2] > src[0] and src[3] > src[1]:
        out.alpha_composite(shadow.crop(src), (max(0, dx), max(0, dy)))
    out.alpha_composite(img)
    return out


@dataclass
class Piece:
    sprite: Image.Image
    x: float          # top-left of sprite in block coordinates (block origin = layout box top-left)
    y: float
    box: tuple        # (x, y, w, h) of the piece's text box in block coordinates (no padding)
    index: int
    kind: str         # block | line | word | char
    word_index: int | None = None


def render_pieces(lay: Layout, granularity: str = "block", color=None, word_colors: dict | None = None,
                  style_override: TextStyle | None = None) -> list[Piece]:
    st = style_override or lay.style
    color = tuple(color or st.color)
    sh = Shaper(st)
    pad = _pad_for(st)
    word_colors = word_colors or {}

    def word_color(i):
        return tuple(word_colors.get(i, color))

    def render_group(word_ids: list[int], idx: int, kind: str) -> Piece:
        boxes = [lay.word_box(i) for i in word_ids]
        x0 = min(b[0] for b in boxes)
        y0 = min(b[1] for b in boxes)
        x1 = max(b[0] + b[2] for b in boxes)
        y1 = max(b[1] + b[3] for b in boxes)
        w, h = int(math.ceil(x1 - x0)) + 2 * pad, int(math.ceil(y1 - y0)) + 2 * pad
        img = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for i in word_ids:
            wd = lay.words[i]
            bx, by, _bw, _bh = lay.word_box(i)
            base = lay.baseline(wd.line) - y0 + pad
            for r in wd.runs:
                _draw_run(d, sh, r, bx - x0 + pad + r.x, base, word_color(i), st)
        img = _with_shadow(img, st)
        return Piece(img, x0 - pad, y0 - pad, (x0, y0, x1 - x0, y1 - y0), idx, kind,
                     word_ids[0] if len(word_ids) == 1 else None)

    if granularity == "block":
        allw = [i for ln in lay.lines for i in ln]
        return [render_group(allw, 0, "block")] if allw else []
    if granularity == "line":
        return [render_group(ln, li, "line") for li, ln in enumerate(lay.lines) if ln]
    if granularity == "word":
        return [render_group([i], i, "word") for i in range(len(lay.words))]
    if granularity == "char":
        pieces = []
        k = 0
        for i, wd in enumerate(lay.words):
            bx, by, _bw, bh = lay.word_box(i)
            base = lay.baseline(wd.line)
            for r in wd.runs:
                f = sh.font(r.family, r.deva)
                # Devanagari: animate whole runs (never split conjunct shaping context)
                units = [r.text] if r.deva else clusters(r.text)
                cx = bx + r.x
                for u in units:
                    adv = (f.getlength(u, language="hi") if r.deva else f.getlength(u)) + \
                          (st.tracking * st.size if (st.tracking and not r.deva) else 0)
                    w, h = int(math.ceil(adv)) + 2 * pad, int(math.ceil(bh)) + 2 * pad
                    img = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
                    d = ImageDraw.Draw(img)
                    _draw_run(d, sh, Run(u, r.face, r.family, deva=r.deva), pad, base - by + pad, word_color(i), st)
                    img = _with_shadow(img, st)
                    pieces.append(Piece(img, cx - pad, by - pad, (cx, by, adv, bh), k, "char", i))
                    k += 1
                    cx += adv
        return pieces
    raise ValueError(f"unknown granularity {granularity!r}")


def render_block(lay: Layout, color=None) -> Piece:
    ps = render_pieces(lay, "block", color)
    return ps[0] if ps else Piece(Image.new("RGBA", (1, 1)), 0, 0, (0, 0, 0, 0), 0, "block")


# ------------------------------------------------------------------ compositing
def mul_alpha(img: Image.Image, opacity: float) -> Image.Image:
    if opacity >= 0.999:
        return img
    if opacity <= 0.001:
        return Image.new("RGBA", img.size, (0, 0, 0, 0))
    out = img.copy()
    a = out.getchannel("A").point(lambda v: int(v * opacity + 0.5))
    out.putalpha(a)
    return out


def place(frame: Image.Image, sprite: Image.Image, x: float, y: float, *, opacity: float = 1.0,
          scale: float = 1.0, rotation: float = 0.0, blur: float = 0.0, clip: tuple | None = None,
          origin: tuple[float, float] | None = None, subpixel: bool = True) -> tuple | None:
    """Composite `sprite` onto `frame` with its top-left at (x, y).

    scale/rotation pivot around `origin` (sprite-local, default center). `clip` is a frame-space
    rectangle (x0, y0, x1, y1). Returns the drawn frame-space bbox or None.
    """
    if opacity <= 0.001 or sprite.width < 1 or sprite.height < 1:
        return None
    sp = sprite
    ox, oy = origin if origin else (sp.width / 2, sp.height / 2)
    if abs(scale - 1.0) > 1e-3:
        nw, nh = max(1, int(round(sp.width * scale))), max(1, int(round(sp.height * scale)))
        sp = sp.resize((nw, nh), Image.BICUBIC)
        x += ox - ox * scale
        y += oy - oy * scale
        ox, oy = ox * scale, oy * scale
    if abs(rotation) > 0.01:
        w0, h0 = sp.size
        sp = sp.rotate(rotation, resample=Image.BICUBIC, expand=True)
        x -= (sp.width - w0) / 2
        y -= (sp.height - h0) / 2
    if blur > 0.3:
        sp = sp.filter(ImageFilter.GaussianBlur(blur))
    if opacity < 0.999:
        sp = mul_alpha(sp, opacity)
    fx, fy = x - math.floor(x), y - math.floor(y)
    ix, iy = math.floor(x), math.floor(y)
    if subpixel and (fx > 0.02 or fy > 0.02):
        sp = sp.transform((sp.width + 1, sp.height + 1), Image.AFFINE, (1, 0, -fx, 0, 1, -fy), resample=Image.BICUBIC)
    # clip to frame and optional clip rect
    cx0, cy0, cx1, cy1 = 0, 0, frame.width, frame.height
    if clip:
        cx0, cy0 = max(cx0, int(math.floor(clip[0]))), max(cy0, int(math.floor(clip[1])))
        cx1, cy1 = min(cx1, int(math.ceil(clip[2]))), min(cy1, int(math.ceil(clip[3])))
    dx0, dy0 = max(ix, cx0), max(iy, cy0)
    dx1, dy1 = min(ix + sp.width, cx1), min(iy + sp.height, cy1)
    if dx1 <= dx0 or dy1 <= dy0:
        return None
    crop = sp.crop((dx0 - ix, dy0 - iy, dx1 - ix, dy1 - iy))
    frame.alpha_composite(crop, (dx0, dy0))
    return (dx0, dy0, dx1, dy1)


def alpha_bbox(img: Image.Image) -> tuple | None:
    return img.getchannel("A").getbbox()
