import unittest

from PIL import Image

from claude_statusline_stickers.imaging import normalize


def padded(canvas, art, at):
    """Return a transparent canvas with one opaque art rectangle pasted at `at`."""
    img = Image.new("RGBA", canvas, (0, 0, 0, 0))
    img.paste(Image.new("RGBA", art, (200, 40, 40, 255)), at)
    return img


class NormalizeTests(unittest.TestCase):
    """Verify that normalization fits the art, not its transparent margin."""

    def test_fits_the_art_and_centres_it(self):
        """Scale off-centre padded art to the full canvas and centre it."""
        result = normalize(padded((640, 320), (100, 50), (10, 200)), 256)
        self.assertEqual(result.size, (256, 256))
        self.assertEqual(result.getbbox(), (0, 64, 256, 192))

    def test_trims_a_source_already_at_target_size(self):
        """Trim a padded source even when its canvas needs no resize."""
        result = normalize(padded((256, 256), (64, 64), (0, 0)), 256)
        self.assertEqual(result.getbbox(), (0, 0, 256, 256))

    def test_keeps_art_without_margin_unchanged(self):
        """Return a full-size source without margin pixel for pixel."""
        source = padded((256, 256), (256, 256), (0, 0))
        self.assertEqual(normalize(source, 256).tobytes(), source.tobytes())

    def test_accepts_a_fully_transparent_source(self):
        """Return an empty canvas when the source has no visible art."""
        result = normalize(Image.new("RGBA", (40, 20), (0, 0, 0, 0)), 256)
        self.assertEqual(result.size, (256, 256))
        self.assertIsNone(result.getbbox())
