"""Font registry: bundled OFL fonts, user/brand fonts, system fonts (license-flagged).

- Variable fonts are set by axis *name* (axis order differs per font).
- Glyph coverage is read from the cmap with fontTools so missing glyphs are detected
  before rendering (no tofu boxes in deliverables).
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..errors import E_NOT_FOUND, StudioError
from ..paths import SKILL_DIR

FONT_DIR = SKILL_DIR / "assets" / "fonts"


@dataclass
class Face:
    path: str
    index: int = 0
    italic: bool = False
    weight: int | None = None          # static weight; None for variable
    wght_range: tuple[int, int] | None = None
    license: str = "OFL"


@dataclass
class Family:
    name: str
    faces: list[Face] = field(default_factory=list)
    scripts: tuple[str, ...] = ("latin",)
    license: str = "OFL"
    category: str = "sans"


def _bundled() -> dict[str, Family]:
    F = FONT_DIR
    fams = [
        Family("Inter", [Face(str(F / "Inter/Inter[opsz,wght].ttf"), wght_range=(100, 900))], ("latin",), category="sans"),
        Family("Instrument Serif", [Face(str(F / "InstrumentSerif/InstrumentSerif-Regular.ttf"), weight=400),
                                    Face(str(F / "InstrumentSerif/InstrumentSerif-Italic.ttf"), weight=400, italic=True)],
               ("latin",), category="serif"),
        Family("Anton", [Face(str(F / "Anton/Anton-Regular.ttf"), weight=400)], ("latin",), category="display"),
        Family("Space Grotesk", [Face(str(F / "SpaceGrotesk/SpaceGrotesk[wght].ttf"), wght_range=(300, 700))],
               ("latin",), category="sans"),
        Family("Noto Sans Devanagari", [Face(str(F / "NotoSansDevanagari/NotoSansDevanagari[wdth,wght].ttf"),
                                             wght_range=(100, 900))], ("devanagari", "latin"), category="sans"),
        Family("Noto Serif Devanagari", [Face(str(F / "NotoSerifDevanagari/NotoSerifDevanagari[wdth,wght].ttf"),
                                              wght_range=(100, 900))], ("devanagari", "latin"), category="serif"),
        Family("Mukta", [Face(str(F / f"Mukta/Mukta-{n}.ttf"), weight=w) for n, w in
                         (("Regular", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700), ("ExtraBold", 800))],
               ("devanagari", "latin"), category="sans"),
        Family("Playfair Display", [Face(str(F / "PlayfairDisplay/PlayfairDisplay[wght].ttf"), wght_range=(400, 900)),
                                    Face(str(F / "PlayfairDisplay/PlayfairDisplay-Italic[wght].ttf"), wght_range=(400, 900),
                                         italic=True)], ("latin",), category="serif"),
    ]
    return {f.name: f for f in fams if all(Path(x.path).exists() for x in f.faces)}


# System fonts: usable locally, but licensing for commercial video is the user's call.
_SYSTEM = [
    ("Kohinoor Devanagari", "/System/Library/Fonts/Kohinoor.ttc", ("devanagari", "latin")),
    ("Avenir Next", "/System/Library/Fonts/Avenir Next.ttc", ("latin",)),
    ("Helvetica Neue", "/System/Library/Fonts/HelveticaNeue.ttc", ("latin",)),
    ("Apple Symbols", "/System/Library/Fonts/Apple Symbols.ttf", ("symbols",)),
    ("Arial Unicode", "/Library/Fonts/Arial Unicode.ttf", ("latin", "devanagari", "symbols")),
]


class Registry:
    def __init__(self, extra_dirs: list[Path] | None = None):
        self.families: dict[str, Family] = _bundled()
        self.warnings: list[str] = []
        for d in extra_dirs or []:
            self._scan_user_dir(Path(d))
        for name, path, scripts in _SYSTEM:
            if Path(path).exists() and name not in self.families:
                self.families[name] = Family(name, [Face(path, 0, license="system")], scripts, license="system",
                                             category="system")

    def _scan_user_dir(self, d: Path) -> None:
        if not d.is_dir():
            return
        try:
            from fontTools.ttLib import TTFont
        except Exception:
            self.warnings.append("fontTools missing; user fonts not scanned")
            return
        for p in sorted(d.rglob("*")):
            if p.suffix.lower() not in (".ttf", ".otf"):
                continue
            try:
                tt = TTFont(str(p), lazy=True)
                nm = tt["name"]
                fam = (nm.getDebugName(16) or nm.getDebugName(1) or p.stem).strip()
                sub = (nm.getDebugName(17) or nm.getDebugName(2) or "Regular").lower()
                w = int(tt["OS/2"].usWeightClass) if "OS/2" in tt else 400
                var = "fvar" in tt
                cmap = tt.getBestCmap() or {}
                tt.close()
            except Exception as e:  # unreadable font: skip with warning
                self.warnings.append(f"font skipped {p.name}: {e}")
                continue
            scripts = ["latin"] if any(0x41 <= c <= 0x7A for c in cmap) else []
            if any(0x0900 <= c <= 0x097F for c in cmap):
                scripts.append("devanagari")
            face = Face(str(p), italic="italic" in sub, weight=None if var else w,
                        wght_range=(100, 900) if var else None, license="user")
            fam_obj = self.families.get(fam)
            if fam_obj is None or fam_obj.license != "user":
                fam_obj = Family(fam, [], tuple(scripts) or ("latin",), license="user", category="user")
                self.families[fam] = fam_obj
            fam_obj.faces.append(face)

    def family(self, name: str) -> Family:
        if name in self.families:
            return self.families[name]
        low = {k.lower(): k for k in self.families}
        if name.lower() in low:
            return self.families[low[name.lower()]]
        raise StudioError(E_NOT_FOUND, f"font family not available: {name!r}",
                          f"available: {sorted(self.families)}; add licensed fonts to 03_MISC_ASSETS/Fonts/")

    def pick_face(self, family: str, weight: int = 400, italic: bool = False) -> Face:
        fam = self.family(family)
        faces = [f for f in fam.faces if f.italic == italic] or fam.faces
        var = [f for f in faces if f.wght_range]
        if var:
            return var[0]
        return min(faces, key=lambda f: abs((f.weight or 400) - weight))


_REG: Registry | None = None


def registry(extra_dirs: list[Path] | None = None) -> Registry:
    global _REG
    if _REG is None or extra_dirs:
        _REG = Registry(extra_dirs)
    return _REG


@lru_cache(maxsize=512)
def load_font(path: str, index: int, size: int, weight: int | None, wght_range: tuple | None):
    from PIL import ImageFont
    from ..tools import raqm_available
    engine = ImageFont.Layout.RAQM if raqm_available() else ImageFont.Layout.BASIC
    f = ImageFont.truetype(path, max(1, int(size)), index=index, layout_engine=engine)
    if wght_range:
        try:
            axes = f.get_variation_axes()
            vals = []
            for ax in axes:
                nm = ax["name"].decode() if isinstance(ax["name"], bytes) else str(ax["name"])
                nm = nm.lower()
                if nm.startswith("weight"):
                    v = weight or ax["default"]
                elif nm.startswith("optical"):
                    v = size * 0.75  # px -> pt-ish; large display sizes get display optical cut
                else:
                    v = ax["default"]
                vals.append(max(ax["minimum"], min(ax["maximum"], v)))
            f.set_variation_by_axes(vals)
        except Exception:
            pass
    return f


def get_font(family: str, size: float, weight: int = 400, italic: bool = False):
    face = registry().pick_face(family, weight, italic)
    w = weight if face.wght_range else None
    return load_font(face.path, face.index, int(round(size)), w, face.wght_range), face


@lru_cache(maxsize=64)
def cmap_for(path: str, index: int = 0) -> frozenset:
    try:
        from fontTools.ttLib import TTFont
    except Exception:
        return frozenset()
    tt = TTFont(path, fontNumber=index, lazy=True)
    cm = frozenset((tt.getBestCmap() or {}).keys())
    tt.close()
    return cm


IGNORABLE = {0x200C, 0x200D, 0xFE0F, 0xFE0E, 0x20}  # ZWNJ, ZWJ, variation selectors, space


def missing_chars(face: Face, text: str) -> list[str]:
    cm = cmap_for(face.path, face.index)
    if not cm:
        return []  # cannot verify (fontTools missing) — reported by capability check
    return sorted({ch for ch in text if ord(ch) not in cm and ord(ch) not in IGNORABLE
                   and unicodedata.category(ch)[0] != "C"})


def script_of(ch: str) -> str:
    o = ord(ch)
    if 0x0900 <= o <= 0x097F or 0xA8E0 <= o <= 0xA8FF:
        return "devanagari"
    if o < 0x250:
        return "latin"
    return "other"


def has_devanagari(text: str) -> bool:
    return any(script_of(c) == "devanagari" for c in text)
