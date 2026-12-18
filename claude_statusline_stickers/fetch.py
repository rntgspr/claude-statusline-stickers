#!/usr/bin/env python3
"""Ingest sprite images into each theme's work folder, normalized to 256².

By default fetches EVERY theme; a theme name fetches just one. Each sprite is
read from its URL or local path and normalized to IMAGE_SIZE×IMAGE_SIZE (contain-fit, no
distortion) into the work dir (config.WORK_THEMES/<theme>/) for build.py.
Idempotent: existing files are skipped unless force is set. Orchestrated by the
`stickers fetch` CLI subcommand.
"""
import io
import os
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

from .config import IMAGE_SIZE
from .imaging import normalize
from .theme import Theme

# A browser-ish UA — some sprite CDNs reject the default urllib agent.
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) claude-statusline-stickers/1.0"


def read_source(sprite):
    """Return the raw image bytes of a sprite's local path or URL.

    A local path expands a leading ~ and resolves from the working directory.
    """
    if sprite.path:
        return Path(sprite.path).expanduser().read_bytes()

    # Some hosts (e.g. nicepng) reject hotlinks without a same-site Referer.
    parts = urllib.parse.urlsplit(sprite.url)
    referer = f"{parts.scheme}://{parts.netloc}/"
    req = urllib.request.Request(sprite.url, headers={"User-Agent": USER_AGENT, "Referer": referer})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def detect_crop(img):
    """Return the (x, y, width, height) box of an image's visible art, or None."""
    box = img.convert("RGBA").getchannel("A").getbbox()
    return box and (box[0], box[1], box[2] - box[0], box[3] - box[1])


def fetch(sprite, dest_dir, force=False, crops=None):
    """Read a sprite's source, normalize to IMAGE_SIZE², and save <key>.png.

    The declared crop wins over detection. Passing a `crops` dict detects the box
    again and stores it there under the sprite's key.
    """
    dest = dest_dir / f"{sprite.key}.png"
    if dest.exists() and not force:
        return "skip (exists)"

    try:
        img = Image.open(io.BytesIO(read_source(sprite)))
    except OSError as err:
        raise RuntimeError(
            f"theme {dest_dir.name!r}, sprite {sprite.name!r}: "
            f"cannot read source {sprite.url or sprite.path!r}: {err}"
        ) from err

    crop = sprite.crop if crops is None else detect_crop(img)
    if crops is not None and crop:
        crops[sprite.key] = crop

    box = None
    if crop:
        x, y, width, height = crop
        box = (x, y, x + width, y + height)
        if min(x, y) < 0 or min(width, height) < 1 or box[2] > img.width or box[3] > img.height:
            raise ValueError(
                f"theme {dest_dir.name!r}, sprite {sprite.name!r}: crop {crop} does not fit "
                f"the {img.width}x{img.height} source; run `stickers fetch --save-crop`"
            )

    src = f"{img.width}x{img.height}"
    normalize(img, IMAGE_SIZE, box).save(dest)
    return f"{src} -> {IMAGE_SIZE}^2"


def run(theme=None, force=False, save_crop=False):
    """Fetch + normalize sprites: every theme by default, or one theme.

    save_crop reads every source again and records its art box in theme.json.
    """
    selected = theme or os.environ.get("STICKERS_THEME")
    themes = [Theme.load(selected)] if selected else Theme.discover()
    for th in themes:
        th.images_dir.mkdir(parents=True, exist_ok=True)
        print(f"theme: {th.name}  ->  {th.images_dir}")
        crops = {} if save_crop else None
        for sprite in th.sprites:
            result = fetch(sprite, th.images_dir, force or save_crop, crops)
            print(f"  {sprite.key:12s} {sprite.name:12s} {result}")

        if save_crop:
            Theme.save_crops(th.name, crops)
            print(f"  crop boxes -> theme.json  ({len(crops)} sprites)")


if __name__ == "__main__":
    run()
