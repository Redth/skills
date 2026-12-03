"""Tests for listing.py's Meta Horizon Store support: the words, the pictures and the answers it checks."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import listing  # noqa: E402
import listing_testkit as kit  # noqa: E402

GRAPHICS = {"heroCover": (3000, 900), "coverLandscape": (2560, 1440), "coverSquare": (1440, 1440),
            "coverPortrait": (1008, 1440), "miniLandscape": (1080, 360), "icon": (512, 512)}
SHOTS = ("counter", "timers", "week", "grocery-list", "recipe")


class MetaCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.config = kit.make_sample(self.root, "meta-quest", pictures=False)
        for i, shot in enumerate(SHOTS):
            self.png("screenshots/en-US/quest/%s.png" % shot, (2560, 1440), rgb=(20 * i, 90, 160))

    def png(self, rel, size, **kw):
        return kit.write_png(os.path.join(self.root, rel), size[0], size[1], **kw)

    def edit(self, change):
        kit.edit_config(self.config, change)

    def meta(self, **values):
        self.edit(lambda d: d["stores"]["meta"].update(values))

    def words(self, **values):
        self.edit(lambda d: d["locales"]["en-US"]["meta"].update(values))

    def add_graphics(self):
        for name, size in GRAPHICS.items():
            self.png("graphics/%s.png" % name, size)
        self.meta(graphics=dict((n, "graphics/%s.png" % n) for n in GRAPHICS))

    def check(self):
        return kit.check_json(self.config)

    def ids(self, severity=None):
        return [f["rule_id"] for f in kit.findings(self.check()[1], severity=severity)]


class TestCheck(MetaCase):
    def test_a_complete_listing_passes_clean(self):
        self.add_graphics()
        code, report = self.check()
        self.assertEqual(report["findings"], [])
        self.assertEqual(code, 0)
        self.assertEqual(report["stores"], ["meta"])
        self.assertIn("meta.comfort.matches", [c["id"] for c in report["checklist"]])

    def test_missing_cover_art_asks_the_user(self):
        code, report = self.check()
        self.assertEqual(code, 0)
        found = kit.findings(report, "meta.hero_cover.required")
        self.assertEqual([f["severity"] for f in found], ["warning"])
        self.assertIn("ask the user for a 3000x900 PNG, or for the direction to design one", found[0]["message"])

    def test_limits(self):
        self.words(name="N" * 41, shortDescription="s" * 501, longDescription="l" * 1501)
        errors = self.ids("error")
        for rid in ("meta.name.length", "meta.short_description.length", "meta.long_description.length"):
            self.assertIn(rid, errors)

    def test_the_name_and_long_description_fall_back(self):
        lst = listing.load_listing(self.config)
        self.assertEqual(lst.resolve("en-US", "meta.name")[0], "Sample Recipes")
        self.assertTrue(lst.resolve("en-US", "meta.longDescription")[0].startswith("Cook with your hands free"))

    def test_answers_are_required_and_known(self):
        self.meta(comfort=None, ageGroup="EVERYONE", genres=["PUZZLE"])
        errors = self.ids("error")
        self.assertIn("meta.comfort.required", errors)
        self.assertIn("meta.age_group.known", errors)
        self.assertIn("meta.genres.known", errors)      # a game's genre on an app

    def test_four_screenshots_are_too_few(self):
        os.unlink(os.path.join(self.root, "screenshots/en-US/quest/recipe.png"))
        self.assertIn("meta.screenshots.minimum", self.ids("error"))

    def test_no_screen_is_no_screenshots(self):
        self.meta(screen=None)
        self.assertIn("meta.screenshots.minimum", self.ids("error"))

    def test_the_same_picture_twice(self):
        self.png("screenshots/en-US/quest/week.png", (2560, 1440), rgb=(0, 90, 160))
        found = kit.findings(self.check()[1], "meta.screenshots.duplicates")
        self.assertEqual(len(found), 1)
        self.assertIn("same picture as", found[0]["message"])

    def test_sizes_are_exact_and_landscape(self):
        self.png("screenshots/en-US/quest/week.png", (1440, 2560))
        self.add_graphics()
        self.png("graphics/icon.png", (1024, 1024))
        errors = self.ids("error")
        self.assertIn("meta.screenshots.size", errors)
        self.assertIn("meta.graphics.size", errors)

    def test_a_see_through_icon(self):
        self.add_graphics()
        self.png("graphics/icon.png", (512, 512), alpha=True)
        self.assertIn("meta.icon.transparency", self.ids("error"))

    def test_a_graphic_path_that_is_wrong(self):
        self.meta(graphics={"logo": "graphics/nope.png"})
        self.assertIn("config.files", self.ids("error"))

    def test_cover_art_per_locale_falls_back(self):
        self.edit(lambda d: d["locales"].update({"de-DE": {"meta": {"shortDescription": "Kochen mit freien Händen."}}}))
        self.png("graphics/en.png", (3000, 900))
        self.png("graphics/de.png", (3000, 900), rgb=(9, 9, 9))
        self.meta(graphics={"heroCover": {"en-US": "graphics/en.png", "de-DE": "graphics/de.png"}})
        lst = listing.load_listing(self.config)
        self.assertEqual(lst.meta_graphic("heroCover", "de-DE").rel, "graphics/de.png")
        self.meta(graphics={"heroCover": {"en-US": "graphics/en.png"}})
        pic = listing.load_listing(self.config).meta_graphic("heroCover", "de-DE")
        self.assertEqual((pic.rel, pic.fell_back), ("graphics/en.png", True))

    def test_a_trailer_is_mp4(self):
        with open(os.path.join(self.root, "trailer.mov"), "wb") as f:
            f.write(b"not a video")
        self.meta(trailer="trailer.mov")
        found = kit.findings(self.check()[1], "meta.trailer.format", "error")
        self.assertIn("is a .mov file; trailers are .mp4", [f["message"] for f in found])

    def test_other_platforms_only_warn(self):
        self.words(shortDescription="Better than on PSVR.")
        found = kit.findings(self.check()[1], "meta.metadata.other_platforms")
        self.assertEqual([f["severity"] for f in found], ["warning"])


if __name__ == "__main__":
    unittest.main()
