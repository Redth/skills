"""Tests for quest.py and apk.py, on an APK made from scratch and a fake of Meta's tool. No network, no account."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import apk  # noqa: E402
import quest  # noqa: E402
import signing_testkit as kit  # noqa: E402

SECRET = "FAKE-not-a-real-secret"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.apk = kit.write_apk(os.path.join(self.tmp, "app.apk"))
        self.plan = os.path.join(self.tmp, "plan.json")
        env = dict((k, v) for k, v in os.environ.items() if not k.startswith(("META_", "OVR_")))
        env.update(META_APP_SECRET=SECRET, OVR_PLATFORM_UTIL=kit.fake_tool(self.tmp))
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def run_quest(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = quest.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def make_plan(self, *extra, **kw):
        return self.run_quest("plan", self.apk, "--channel", kw.get("channel", "alpha"), "--app-id", "10001234",
                              "--age-group", "TEENS_AND_ADULTS", "--plan", self.plan,
                              "--config", os.path.join(self.tmp, "none.json"), *extra)

    def called(self):
        path = os.path.join(self.tmp, "called.txt")
        return open(path).read().split("\n") if os.path.exists(path) else None


class Check(Base):
    def ids(self, **kw):
        kit.write_apk(self.apk, **kw)
        code, out = self.run_quest("check", self.apk, "--json")
        found = json.loads(out)["findings"]
        self.assertEqual(code, 1 if any(f["severity"] == "error" for f in found) else 0)
        return [f["id"] for f in found if f["severity"] == "error"]

    def test_a_good_build_passes(self):
        self.assertEqual(self.ids(), [])
        info = apk.read(self.apk)
        self.assertEqual((info["package"], info["versionCode"], info["schemes"], info["immersive"]),
                         ("com.example.samplerecipes", 12, ["v2"], True))

    def test_what_each_fault_says(self):
        for kw, rid in (({"debuggable": True}, "debuggable"), ({"location": 2}, "install_location"),
                        ({"min_sdk": 26}, "min_sdk"), ({"target": 36}, "target_sdk"), ({"tracking": False}, "headtracking"),
                        ({"recents": False}, "recents"), ({"devices": None}, "supported_devices"),
                        ({"scheme": None}, "signature.v2"), ({"cert": b"CN=Android Debug"}, "signature.debug"),
                        ({"abis": ("armeabi-v7a",)}, "abi.arm64")):
            self.assertEqual(self.ids(**kw), ["quest." + rid], kw)

    def test_a_2d_app_may_target_later_and_needs_no_head_tracking(self):
        self.assertEqual(self.ids(vr=False, tracking=False, target=37), [])

    def test_an_older_target_only_warns(self):
        self.assertEqual(self.ids(target=32), [])

    def test_auto_rotation_is_warned_about(self):
        kit.write_apk(self.apk, orientation=11)
        code, out = self.run_quest("check", self.apk)
        self.assertEqual(code, 0)
        self.assertIn("[quest.orientation] (observed)", out)
        self.assertNotIn("quest.orientation", self.run_quest("check", kit.write_apk(self.apk))[1])

    def test_updates_go_up_and_keep_their_key(self):
        _, out = self.run_quest("check", self.apk, "--last-version-code", "12", "--cert", "00" * 32)
        self.assertIn("[quest.version_code]", out)
        self.assertIn("[quest.signature.changed]", out)

    def test_not_an_apk(self):
        with open(self.apk, "wb") as f:
            f.write(b"hello")
        self.assertEqual(self.run_quest("check", self.apk)[0], 3)


class Plan(Base):
    def test_a_plan_sends_nothing(self):
        code, out = self.make_plan("--notes", "Timers")
        self.assertEqual(code, 0, out)
        self.assertIn("nothing was sent", out)
        self.assertIsNone(self.called())
        self.assertNotIn(SECRET, open(self.plan).read())

    def test_production_is_refused_by_any_name(self):
        for name in ("store", "STORE", "Live", "production", "Production (Store)", " store ", ""):
            self.assertEqual(self.make_plan(channel=name)[0], 2, name)
            self.assertEqual(self.run_quest("move", "--from", "rc", "--to", name, "--app-id", "1")[0], 2, name)
        self.assertFalse(os.path.exists(self.plan))

    def test_the_age_group_and_app_are_never_guessed(self):
        none = ["--config", os.path.join(self.tmp, "none.json"), "--plan", self.plan]
        code, out = self.run_quest("plan", self.apk, "--channel", "alpha", "--app-id", "1", *none)
        self.assertEqual(code, 3)
        self.assertIn("the age group isn't set: ask the user", out)
        code, out = self.run_quest("plan", self.apk, "--channel", "alpha", "--age-group", "CHILDREN", *none)
        self.assertEqual(code, 3)

    def test_they_come_from_the_listing(self):
        cfg = os.path.join(self.tmp, "store-listing.json")
        with open(cfg, "w") as f:
            json.dump({"app": {"ids": {"meta": {"appId": "777"}}}, "stores": {"meta": {"ageGroup": "MIXED_AGES"}}}, f)
        self.assertEqual(self.run_quest("plan", self.apk, "--channel", "beta", "--config", cfg, "--plan", self.plan)[0], 0)
        plan = json.load(open(self.plan))
        self.assertEqual((plan["appId"], plan["ageGroup"]), ("777", "MIXED_AGES"))

    def test_errors_stop_it_unless_accepted(self):
        kit.write_apk(self.apk, recents=False)
        self.assertEqual(self.make_plan()[0], 1)
        self.assertEqual(self.make_plan("--accept", "quest.recents")[0], 0)
        self.assertEqual(json.load(open(self.plan))["accepted"], ["quest.recents"])


class Apply(Base):
    def test_it_does_the_plan_and_hides_the_secret(self):
        self.make_plan("--notes", "Timers", "--draft")
        code, out = self.run_quest("apply", self.plan)
        self.assertEqual(code, 0, out)
        args = self.called()
        self.assertEqual(args[0], "upload-quest-build")
        for flag, value in (("--channel", "alpha"), ("--age-group", "TEENS_AND_ADULTS"), ("--notes", "Timers"),
                            ("--app-id", "10001234"), ("--app-secret", SECRET)):
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertIn("--draft", args)
        self.assertNotIn(SECRET, out)       # the fake tool prints it

    def test_a_changed_apk_is_refused(self):
        self.make_plan()
        kit.write_apk(self.apk, code=13)
        self.assertEqual(self.run_quest("apply", self.plan)[0], 2)
        self.assertIsNone(self.called())

    def test_an_edited_plan_cannot_reach_production(self):
        self.make_plan()
        plan = json.load(open(self.plan))
        plan["channel"] = "Store"
        json.dump(plan, open(self.plan, "w"))
        self.assertEqual(self.run_quest("apply", self.plan)[0], 2)
        self.assertIsNone(self.called())

    def test_no_credentials_or_tool(self):
        self.make_plan()
        with mock.patch.dict(os.environ, {"OVR_PLATFORM_UTIL": os.path.join(self.tmp, "gone")}):
            self.assertEqual(self.run_quest("apply", self.plan)[0], 3)
        del os.environ["META_APP_SECRET"]
        self.assertEqual(self.run_quest("apply", self.plan)[0], 3)
        self.assertIsNone(self.called())

    def test_the_tools_failure_is_passed_on(self):
        self.make_plan()
        kit.fake_tool(self.tmp, code=5)
        code, out = self.run_quest("apply", self.plan)
        self.assertEqual(code, 1)
        self.assertIn("exit 5", out)

    def test_moving_a_build(self):
        self.run_quest("move", "--from", "beta", "--to", "rc", "--app-id", "10001234", "--age-group", "CHILDREN",
                       "--plan", self.plan)
        self.assertEqual(self.run_quest("apply", self.plan)[0], 0)
        args = self.called()
        self.assertEqual(args[0], "set-release-channel-build")
        self.assertEqual(args[args.index("--source-channel") + 1], "beta")
        self.assertEqual(args[args.index("--destination-channel") + 1], "rc")


if __name__ == "__main__":
    unittest.main()
