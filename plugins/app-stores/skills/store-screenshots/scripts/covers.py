#!/usr/bin/env python3
"""covers.py: render the Meta Horizon Store's cover art from one design (``cover-art.json``).

    covers.py [--config cover-art.json] [--out FOLDER] [--only heroCover,icon] [--guides]

One picture (the user's, or one drawn to their direction and approved) and the app's exact title, drawn at each size
``rules/meta.json`` lists: the title stays in the middle 80% x 60% of every cover, clear of the edges Meta crops. The
icon has no title. Writes ``<out>/<locale>/<cover>.png`` (the icon too, so a locale's folder is complete) and prints
the ``stores.meta.graphics`` to put in ``store-listing.json``. ``--guides`` outlines the safe area, to look at: those
go in ``<out>-guides`` and are never for the store.

The config's ``direction`` is what the user asked for, in their words: without it nothing is drawn.

Exit codes: 0 done; 1 a cover couldn't be drawn right; 3 usage or environment (the config, a file, no Chrome).
Stdlib only, no network.
"""

from __future__ import annotations

import argparse
import html
import os
import string
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from appstores_lib import chrome  # noqa: E402
from appstores_lib import jsonio  # noqa: E402
from appstores_lib import png  # noqa: E402
from appstores_lib import rules  # noqa: E402
from appstores_lib import schema  # noqa: E402

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COVERS = ("heroCover", "coverLandscape", "coverSquare", "coverPortrait", "miniLandscape", "icon")
MIN_TITLE_PX = 32   # Meta recommends nothing under 24 pt (VRC.Quest.Asset.8): 32 CSS px
RTL = ("ar", "fa", "he", "ur")


class UsageError(Exception):
    """A usage or environment problem: exit 3 with this message."""


def load_config(path):
    """The checked config, with its files made absolute."""
    if not os.path.isfile(path):
        raise UsageError("no config at %s: ask the user what the cover art should be first (references/covers.md)"
                         % path)
    cfg = jsonio.load(path)
    problems = schema.validate(cfg, jsonio.load(os.path.join(SKILL_DIR, "schema", "cover-art.schema.json")))
    if problems:
        raise UsageError("%s: %s" % (path, "; ".join(problems)))
    if not cfg["title"]:
        raise UsageError("%s: title names no locale" % path)
    base = os.path.dirname(os.path.abspath(path))

    def need(rel):
        full = os.path.normpath(os.path.join(base, rel))
        if not os.path.isfile(full):
            raise UsageError("%s doesn't exist" % rel)
        return full
    cfg["art"] = need(cfg["art"])
    if cfg.get("logo"):
        cfg["logo"] = need(cfg["logo"])
    if (cfg.get("font") or {}).get("src"):
        cfg["font"]["src"] = need(cfg["font"]["src"])
    for over in (cfg.get("covers") or {}).values():
        if over.get("art"):
            over["art"] = need(over["art"])
    cfg["out"] = os.path.normpath(os.path.join(base, cfg.get("out") or "graphics/meta"))
    return cfg


def page(cfg, cover, locale, guides=False):
    """One cover's page, as HTML."""
    over = (cfg.get("covers") or {}).get(cover) or {}
    focus = over.get("focus") or cfg.get("focus") or [0.5, 0.5]
    place = over.get("place") or cfg.get("place") or "center"
    font, shade = cfg.get("font") or {}, cfg.get("shade") or {}
    face = ""
    if font.get("src"):
        face = '@font-face { font-family: "%s"; src: url("%s"); font-weight: 100 900; }' % (
            font["family"], chrome.to_url(font["src"]))
    if cover == "icon":
        title = ""
    elif cfg.get("logo"):
        title = '<img class="logo" src="%s" alt="">' % html.escape(chrome.to_url(cfg["logo"]), quote=True)
    else:
        title = '<div class="title">%s</div>' % html.escape(cfg["title"][locale])
    with open(os.path.join(SKILL_DIR, "templates", "cover.html"), encoding="utf-8") as f:
        template = string.Template(f.read())
    return template.substitute(
        lang=locale, dir="rtl" if locale.split("-")[0] in RTL else "ltr", font_face=face,
        family='"%s", sans-serif' % font["family"] if font.get("family") else "sans-serif",
        weight=font.get("weight") or 800, ink=cfg.get("ink") or "#FFFFFF",
        art=html.escape(chrome.to_url(over.get("art") or cfg["art"]), quote=True),
        focus="%g%% %g%%" % (focus[0] * 100, focus[1] * 100), shade=shade.get("color") or "#000000",
        strength=0 if cover == "icon" else shade.get("strength", 0.45),
        shade_y={"top": "30%", "center": "50%", "bottom": "70%"}[place],
        justify={"top": "flex-start", "center": "center", "bottom": "flex-end"}[place], title=title,
        guide="guide" if guides and cover != "icon" else "")


def render(cfg, covers, guides=False, log=print):
    """Draw every cover in every locale. Returns the number that aren't right."""
    slots = rules.load("meta", os.path.join(SKILL_DIR, "rules")).slots
    out = cfg["out"] + ("-guides" if guides else "")
    bad = 0
    with tempfile.TemporaryDirectory() as tmp, chrome.Chrome() as browser:
        for locale in cfg["title"]:
            for cover in covers:
                w, h = slots[cover]["sizes"][0]
                src = os.path.join(tmp, "cover.html")
                with open(src, "w", encoding="utf-8") as f:
                    f.write(page(cfg, cover, locale, guides))
                dst = os.path.join(out, locale, cover + ".png")
                report = browser.render(src, w, h, dst)
                problems = list(report.get("errors") or [])
                titled = cover != "icon" and not cfg.get("logo")
                if titled and not report.get("fits"):
                    problems.append("the title doesn't fit the safe area")
                elif titled and report.get("titlePx", 0) < MIN_TITLE_PX:
                    problems.append("the title is %d px; at least %d reads" % (report.get("titlePx", 0), MIN_TITLE_PX))
                info = png.info(dst)
                if (info.width, info.height) != (w, h) or info.has_alpha:
                    problems.append("came out %dx%d%s" % (info.width, info.height, " with alpha" * info.has_alpha))
                bad += bool(problems)
                log("%s %s%s" % ("wrong" if problems else "wrote", os.path.relpath(dst),
                                 ": " + "; ".join(problems) if problems else ""))
    return bad


def main(argv=None):
    """The command line; returns the exit code."""
    p = argparse.ArgumentParser(prog="covers.py", description="Render the Meta Horizon Store's cover art.")
    p.add_argument("--config", default="cover-art.json")
    p.add_argument("--out", help="instead of the config's: a direction being explored")
    p.add_argument("--only", help="comma-separated covers: " + ",".join(COVERS))
    p.add_argument("--guides", action="store_true", help="outline the safe area, into <out>-guides")
    try:
        args = p.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 3
    try:
        covers = [c.strip() for c in args.only.split(",")] if args.only else list(COVERS)
        unknown = [c for c in covers if c not in COVERS]
        if unknown:
            raise UsageError("unknown cover %s (%s)" % (", ".join(unknown), ", ".join(COVERS)))
        cfg = load_config(args.config)
        if args.out:
            cfg["out"] = os.path.abspath(args.out)
        bad = render(cfg, covers, args.guides)
    except (UsageError, jsonio.JsonError, chrome.ChromeNotFound) as e:
        sys.stderr.write("covers.py: %s\n" % e)
        return 3
    except chrome.ChromeError as e:
        sys.stderr.write("covers.py: Chrome couldn't draw it: %s\n" % e)
        return 1
    print("Look at every picture at full size, and small, before it goes in the listing.")
    if not args.guides and not args.out and not args.only:
        print("In store-listing.json, stores.meta.graphics (paths from its own folder): "
              '"<cover>": { "<locale>": "%s/<locale>/<cover>.png" }' % os.path.relpath(cfg["out"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
