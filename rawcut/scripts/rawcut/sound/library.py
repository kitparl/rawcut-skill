"""Bundled licensed recordings. Copy only selected files to the workspace."""
from ..config import skill_path
from ..errors import E_EXISTS, E_VALIDATION, StudioError
from ..jsonio import atomic_write_bytes, read_json, sha256_file, write_json

CATALOG = {
    "carefree": ("music", "Carefree · ukulele, marimba, 96 BPM", "Kevin MacLeod",
                 "https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037"),
    "theme": ("music", "Spooky Dungeon · 8-bit loop", "Memoraphile / You're Perfect Studio",
              "https://opengameart.org/content/spooky-dungeon"),
    "boss": ("music", "Epic Boss Battle · orchestral tension", "Juhani Junkala",
             "https://opengameart.org/content/boss-battle-music"),
    **{name: ("sfx", title, "Kenney", "https://kenney.nl/assets/" +
              ("rpg-audio" if name in ("miss", "kill") else "music-jingles"))
       for name, title in {"miss": "Soft cloth whoosh", "kill": "Chop impact", "hit": "Hit 02",
                           "crit": "Hit 08", "hurt": "Hit 10", "died": "Hit 15", "levelup": "8-bit win"}.items()},
}
CUES = {"whoosh": "miss", "boom": "kill", "pop": "hit", "ding": "levelup", "zip": "crit",
        "bed_neutral": "theme", "bed_problem": "boss", "bed_solution": "carefree"}


def metadata(name):
    if name not in CATALOG:
        raise StudioError(E_VALIDATION, "unknown sound", "see sound library")
    role, title, author, url = CATALOG[name]
    by = name == "carefree"
    return dict(id=name, source="incompetech" if by else "OpenGameArt" if role == "music" else "Kenney",
                role=role, title=title, author=author, pageURL=url, license="CC BY 4.0" if by else "CC0 1.0",
                license_url="https://creativecommons.org/" + ("licenses/by/4.0/" if by else "publicdomain/zero/1.0/"),
                commercial_use=True, attribution_required=by,
                attribution=("Carefree by Kevin MacLeod (incompetech.com), CC BY 4.0 "
                             "https://creativecommons.org/licenses/by/4.0/ · edited and mixed for this video" if by else ""))


def install(ws, name):
    meta = metadata(name)
    src = skill_path("assets", "audio", name + (".mp3" if name == "carefree" else ".ogg"))
    root = ws.shared_misc_dir("Music" if meta["role"] == "music" else "SFX")
    dest = ws.safe_path(root / "rawcut" / src.name)
    side = ws.safe_path(str(dest) + ".provenance.json")
    if dest.exists() or side.exists():
        if not dest.is_file() or sha256_file(src) != sha256_file(dest) or read_json(side) != meta:
            raise StudioError(E_EXISTS, f"occupied sound destination {dest}")
        return dest
    atomic_write_bytes(dest, src.read_bytes())
    write_json(side, meta)
    return dest
