import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SCRIPT = Path(__file__).parents[1] / "claude_statusline_stickers/statusline/stickers-command.sh"
PLACEHOLDER = "\U0010EEEE"


class StatuslineTests(unittest.TestCase):
    """Verify that the script picks its layout from the hosting terminal."""

    def render(self, **env):
        """Render a hero project in a fake HOME, with a `ps` that lists no client."""
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            cache = home / ".claude/claude-statusline-stickers"
            cache.mkdir(parents=True)
            (cache / "manifest.json").write_text(
                json.dumps({"agents": {"hero": {"txt": "font_demo_hero.txt"}}})
            )
            (cache / "font_demo_hero.txt").write_text("GLYPH\n")
            Image.new("RGBA", (256, 128), (9, 9, 9, 255)).save(cache / "image_demo_hero.png")

            (home / "ps").write_text("#!/bin/sh\n")
            (home / "ps").chmod(0o755)
            (home / "hero").mkdir()
            payload = {
                "cwd": str(home / "hero"),
                "model": {"display_name": "Opus"},
                "context_window": {
                    "used_percentage": 72,
                    "total_input_tokens": 289010,
                    "context_window_size": 1000000,
                },
                "rate_limits": {"seven_day": {"used_percentage": 17.4}},
            }
            out = subprocess.run(
                ["/bin/bash", str(SCRIPT)],
                input=json.dumps(payload).encode(),
                env={
                    "HOME": str(home),
                    "PATH": f"{home}:{os.environ['PATH']}",
                    "TMPDIR": str(home),
                    "COLUMNS": "160",
                    "LANG": "en_US.UTF-8",
                    **env,
                },
                capture_output=True,
                check=True,
            ).stdout.decode()
        return re.sub(r"\x1b\[[0-9;]*m", "", out)

    def test_rex_draws_the_image_beside_the_info_rows(self):
        """Print a 16x4 placeholder grid for a 256x128 image, and no font glyph."""
        for env in ({"TERM_PROGRAM": "rex"}, {"REX_BLOCK": "block:1"}):
            with self.subTest(env=env):
                out = self.render(**env)
                self.assertEqual(out.count(PLACEHOLDER), 16 * 4)
                self.assertNotIn("GLYPH", out)
                rows = out.split("\n")
                self.assertTrue(rows[1].startswith("ctx ") and "72%" in rows[1])
                self.assertTrue(rows[2].startswith("wek ") and "17%" in rows[2])
                self.assertTrue(rows[3].startswith("289k/1.0M"))
                self.assertTrue(rows[4].startswith("Opus"))

    def test_other_terminals_keep_the_font_glyph(self):
        """Print the glyph text in any other terminal, even one opened from Rex."""
        for env in (
            {"TERM_PROGRAM": "iTerm.app"},
            {"TERM_PROGRAM": "WarpTerminal"},
            {"TERM_PROGRAM": "tmux", "REX_BLOCK": "block:1"},
            {},
        ):
            with self.subTest(env=env):
                out = self.render(**env)
                self.assertNotIn(PLACEHOLDER, out)
                self.assertTrue(out.endswith("\nGLYPH"))
