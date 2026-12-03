"""Tests for covers.py: the direction it needs, the pages it draws and (with Chrome) the pictures themselves."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import covers  # noqa: E402
from appstores_lib import chrome, png  # noqa: E402

try:
    CHROME = chrome.find_chrome()
except chrome.ChromeNotFound:
    CHROME = None

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 9"><rect width="16" height="9" fill="#16473A"/></svg>'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        with open(os.path.join(self.tmp, "art.svg"), "w", encoding="utf-8") as f:
            f.write(SVG)
        self.cfg = {"version": 1, "direction": "Deep green, our name big.", "art": "art.svg",
                    "title": {"en-US": "Sample Recipes"}}

    def run_covers(self, *args):
        path = os.path.join(self.tmp, "cover-art.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = covers.main(["--config", path] + list(args))
        return code, out.getvalue(), err.getvalue()


class Config(Base):
    def test_no_direction_draws_nothing(self):
        for value in (None, "", "   "):
            self.cfg["direction"] = value
            code, _, err = self.run_covers()
            self.assertEqual(code, 3)
            self.assertIn("direction", err)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "graphics")))

    def test_no_config_says_to_ask(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(covers.main(["--config", os.path.join(self.tmp, "nope.json")]), 3)
        self.assertIn("ask the user", err.getvalue())

    def test_missing_art_or_title(self):
        self.cfg["art"] = "gone.png"
        self.assertEqual(self.run_covers()[0], 3)
        self.cfg.update(art="art.svg", title={})
        code, _, err = self.run_covers()
        self.assertEqual(code, 3)
        self.assertIn("title", err)

    def test_the_icon_has_no_title_and_words_are_escaped(self):
        self.cfg["title"]["en-US"] = "Salt & <Pepper>"
        self.cfg["art"] = os.path.join(self.tmp, "art.svg")
        self.assertIn("Salt &amp; &lt;Pepper&gt;", covers.page(self.cfg, "heroCover", "en-US"))
        self.assertNotIn("Pepper", covers.page(self.cfg, "icon", "en-US"))

    def test_one_shape_can_have_its_own_focus(self):
        self.cfg["art"] = os.path.join(self.tmp, "art.svg")
        self.cfg["covers"] = {"coverPortrait": {"focus": [0.25, 1]}}
        self.assertIn("object-position: 25% 100%", covers.page(self.cfg, "coverPortrait", "en-US"))
        self.assertIn("object-position: 50% 50%", covers.page(self.cfg, "heroCover", "en-US"))


@unittest.skipUnless(CHROME, "needs Google Chrome or Chromium")
class Pictures(Base):
    def test_exact_sizes_with_no_alpha(self):
        code, out, err = self.run_covers()
        self.assertEqual(code, 0, out + err)
        want = {"heroCover": (3000, 900), "coverLandscape": (2560, 1440), "coverSquare": (1440, 1440),
                "coverPortrait": (1008, 1440), "miniLandscape": (1080, 360), "icon": (512, 512)}
        for name, size in want.items():
            info = png.info(os.path.join(self.tmp, "graphics", "meta", "en-US", name + ".png"))
            self.assertEqual((info.width, info.height, info.has_alpha), size + (False,), name)

    def test_a_title_too_long_to_read_is_reported(self):
        self.cfg["title"]["en-US"] = "W" * 60
        code, out, _ = self.run_covers("--only", "miniLandscape")
        self.assertEqual(code, 1)
        self.assertIn("wrong", out)


if __name__ == "__main__":
    unittest.main()
