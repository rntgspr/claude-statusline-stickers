"""Theme loading: a theme is a self-contained folder of sprites + font config.

Each theme is themes/<name>/ — a theme.json (a permanent codepointSlot; the
sprite list: name, cache key, one source — url or path —, optional crop box,
optional agentNames; plus an optional emoji probe) and the sprite PNGs. theme.json ships in the package
(read-only); the PNGs live in the work dir, fetched there. The active theme is
chosen by STICKERS_THEME (default "pokemon"); building with no theme set builds
every theme into one font. The font family name is fixed (config.FAMILY),
shared by all.
"""
import json
import os
from dataclasses import dataclass
from typing import Optional

from .config import BUILD_DIR, BUNDLED_THEMES, WORK_THEMES

CROP_KEYS = ("x", "y", "width", "height")


@dataclass(frozen=True)
class Sprite:
    """One sprite: display name, cache key, its single source (url or path), and
    the agent names that should display it in the statusline."""

    name: str
    key: str
    url: Optional[str] = None      # remote source; exclusive with path
    path: Optional[str] = None     # local source; exclusive with url
    crop: Optional[tuple] = None   # (x, y, width, height) of the art in the source
    agent_names: tuple = ()        # workspace/agent names that map to this sprite


@dataclass(frozen=True)
class Theme:
    """A named sprite set rendered into the (fixed-family) glyph font."""

    name: str
    sprites: tuple         # tuple[Sprite, ...]
    emoji_probe: Optional[tuple] = None  # (codepoint:int, sprite_name:str) or None
    # Permanent codepoint slot, declared by theme.json. None when the file omits
    # it — build.py raises a named error rather than guess, because a guessed
    # slot is exactly the positional layout this field exists to replace.
    codepoint_slot: Optional[int] = None

    @classmethod
    def _theme_json(cls, name):
        """Locate a theme's theme.json — a user override in the work dir wins
        over the definition bundled in the package."""
        for base in (WORK_THEMES, BUNDLED_THEMES):
            path = base / name / "theme.json"
            if path.is_file():
                return path
        raise FileNotFoundError(f"no theme.json for theme {name!r}")

    @classmethod
    def load(cls, name=None):
        """Load <name>/theme.json (or STICKERS_THEME, default "pokemon")."""
        name = name or os.environ.get("STICKERS_THEME") or "pokemon"
        data = json.loads(cls._theme_json(name).read_text())

        for s in data["sprites"]:
            if bool(s.get("url")) == bool(s.get("path")):
                raise ValueError(
                    f"theme {data['name']!r}, sprite {s['name']!r}: "
                    f"declare exactly one of url or path "
                    f"(url={s.get('url')!r}, path={s.get('path')!r})"
                )

        sprites = tuple(
            Sprite(
                name=s["name"],
                key=s["key"],
                url=s.get("url"),
                path=s.get("path"),
                crop=tuple(s["crop"][k] for k in CROP_KEYS) if s.get("crop") else None,
                agent_names=tuple(s.get("agentNames", [])),
            )
            for s in data["sprites"]
        )
        probe = data.get("emoji_probe")
        emoji_probe = (int(probe["codepoint"], 16), probe["sprite"]) if probe else None

        return cls(
            name=data["name"],
            sprites=sprites,
            emoji_probe=emoji_probe,
            codepoint_slot=data.get("codepointSlot"),
        )

    @classmethod
    def save_crops(cls, name, crops):
        """Record each sprite's crop box, keyed by sprite key, in theme.json."""
        path = cls._theme_json(name)
        data = json.loads(path.read_text())
        for s in data["sprites"]:
            if s["key"] in crops:
                s["crop"] = dict(zip(CROP_KEYS, crops[s["key"]]))
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    @classmethod
    def discover(cls):
        """Load every theme (alphabetical) — bundled themes plus any the user
        added under the work dir."""
        names = set()
        for base in (BUNDLED_THEMES, WORK_THEMES):
            if base.is_dir():
                names |= {d.name for d in base.iterdir() if (d / "theme.json").is_file()}
        return [cls.load(n) for n in sorted(names)]

    # --- per-theme paths (PNGs in the work dir, single-theme build output) ---

    @property
    def images_dir(self):
        """The theme's working folder — where the sprite PNGs are fetched."""
        return WORK_THEMES / self.name

    @property
    def build_fonts(self):
        """Local dir a single-theme build writes its font to."""
        return BUILD_DIR / self.name / "fonts"

    @property
    def build_cache(self):
        """Local dir a single-theme build writes its statusline files to."""
        return BUILD_DIR / self.name / "cache"
