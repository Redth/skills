"""The ``quest`` driver: an app on a Meta Quest headset connected by USB (or Wi-Fi adb).

It launches the app (or a deep link) over adb, as the ``adb`` driver does, and takes each picture with Meta's own
``metavr capture screenshot`` at the device's width and height (``target.metavr`` names the program; ``target.capture:
"adb"`` uses ``screencap`` instead, whose picture is whatever the headset's display holds). It lays nothing out and
changes no setting: no display size, density, language, dark mode, animations or status bar.

An immersive app has no views to find or tap, so a screen is reached by what the app does when it starts: launch
arguments or a deep link (a screenshot mode), a wait, or a script. Where the player looks is the app's to set too.

Not yet run on a headset: ``metavr``'s arguments are from its documentation (read 2026-12-03).
"""

from __future__ import annotations

import os

from . import adb
from . import base


class QuestDriver(adb.AdbDriver):
    """An app on a connected headset, changing nothing on it."""

    NAME = "quest"
    STEPS = ("launch", "deepLink", "wait", "settle", "script")
    FINDERS = ()
    MANAGES_DEVICE = False

    def prepare(self, device, plan):
        """Connect to the headset the plan names, install the app if it says one, and wake the headset."""
        t = device.get("target") or {}
        self.adb = [t.get("adb") or self._sdk_tool("adb", "platform-tools")]
        self.metavr = t.get("metavr") or "metavr"
        self.serial = t.get("serial")
        if not self.serial:
            raise base.DriverError("%s needs target.serial: the headset's, from adb devices (the user names it)"
                                   % device["id"])
        if not base.DRY_RUN and self.serial not in self.connected():
            raise base.DriverError("no headset %s is connected: plug it in, put it on and accept Allow USB debugging "
                                   "(adb devices)" % self.serial)
        self.info["device"] = "headset"
        apk = (device.get("app") or {}).get("apk")
        if apk:
            path = self.path(apk)
            if not base.DRY_RUN and not os.path.isfile(path):
                raise base.DriverError("the APK to install isn't there: %s (build it first)" % path)
            self.adb_run("install", "-r", path, timeout=900)
        self.grant(device)
        if t.get("capture") != "adb":
            base.run([self.metavr, "-d", self.serial, "device", "wake"], check=False)
        if len(device.get("locales") or []) > 1:
            self.warnings.append("the headset's language isn't changed: have the app take it from its launch arguments, "
                                 "or every locale's pictures are the same")

    def record_support(self, device):
        """A headset's recording isn't the flat picture ``screenrecord`` is for."""
        return "the quest driver can't record: use Meta VR Developer Hub or the headset's Camera app (references/quest.md)"

    def screenshot(self, device, path):
        """Meta's capture at the device's size, or the display as it is with ``target.capture: "adb"``."""
        if (device.get("target") or {}).get("capture") == "adb":
            adb.AdbDriver.screenshot(self, device, path)
            return
        base.run([self.metavr, "-d", self.serial, "capture", "screenshot", "--width", device["width"], "--height",
                  device["height"], "-o", path], timeout=120)
        if not base.DRY_RUN and not os.path.isfile(path):
            raise base.DriverError("metavr wrote no picture")


DRIVER = QuestDriver
