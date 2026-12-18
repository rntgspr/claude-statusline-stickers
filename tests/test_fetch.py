import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from claude_statusline_stickers import fetch as fetch_module
from claude_statusline_stickers import theme as theme_module


def write_local_theme(root, path, **extra):
    """Write a one-sprite local theme manifest, with optional sprite fields."""
    folder = root / "local"
    folder.mkdir(parents=True)
    (folder / "theme.json").write_text(
        json.dumps(
            {
                "name": "local",
                "sprites": [
                    {"name": "sprite", "key": "sprite", "path": path, **extra},
                ],
            }
        )
    )


class FetchTests(unittest.TestCase):
    """Verify local sprite ingestion uses the normal fetch pipeline."""

    def test_fetch_path_expands_home_and_normalizes(self):
        """Fetch a home-relative local sprite into the normalized work theme folder."""
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
            work = tmp_path / "work"
            source = tmp_path / "sprite.png"
            Image.new("RGBA", (2, 1), (20, 40, 60, 128)).save(source)
            with patch.dict(os.environ, {"HOME": str(tmp_path)}):
                with patch.object(theme_module, "WORK_THEMES", work / "themes"):
                    write_local_theme(work / "themes", "~/sprite.png")
                    fetch_module.run("local")

            result = Image.open(work / "themes" / "local" / "sprite.png").convert("RGBA")
            self.assertEqual(result.size, (256, 256))
            self.assertLess(result.getchannel("A").getextrema()[0], 255)

    def run_fetch(self, tmp_path, crop=None, **options):
        """Fetch a 40x20 source whose 10x10 art sits at (20, 5)."""
        themes = tmp_path / "themes"
        source = tmp_path / "sprite.png"
        img = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
        img.paste(Image.new("RGBA", (10, 10), (20, 40, 60, 255)), (20, 5))
        img.save(source)
        write_local_theme(themes, str(source), **({"crop": crop} if crop else {}))
        with patch.object(theme_module, "WORK_THEMES", themes):
            fetch_module.run("local", **options)
        return themes / "local"

    def test_save_crop_records_the_art_box_in_theme_json(self):
        """Write the detected art box back to the theme definition."""
        with tempfile.TemporaryDirectory() as directory:
            folder = self.run_fetch(Path(directory), save_crop=True)
            sprite = json.loads((folder / "theme.json").read_text())["sprites"][0]
            self.assertEqual(sprite["crop"], {"x": 20, "y": 5, "width": 10, "height": 10})

    def test_fetch_leaves_theme_json_alone_by_default(self):
        """Keep the definition untouched without the explicit option."""
        with tempfile.TemporaryDirectory() as directory:
            folder = self.run_fetch(Path(directory))
            self.assertNotIn("crop", json.loads((folder / "theme.json").read_text())["sprites"][0])

    def test_declared_crop_wins_over_detection(self):
        """Use the recorded box, here twice as wide as the art."""
        with tempfile.TemporaryDirectory() as directory:
            folder = self.run_fetch(Path(directory), {"x": 20, "y": 5, "width": 20, "height": 10})
            alpha = Image.open(folder / "sprite.png").getchannel("A")
            self.assertEqual(alpha.getpixel((60, 128)), 255)
            self.assertEqual(alpha.getpixel((200, 128)), 0)

    def test_crop_outside_the_source_fails_by_name(self):
        """Reject a recorded box the current source no longer contains."""
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "local.*sprite.*crop"):
                self.run_fetch(Path(directory), {"x": 20, "y": 5, "width": 99, "height": 10})
