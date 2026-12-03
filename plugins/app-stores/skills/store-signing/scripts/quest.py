#!/usr/bin/env python3
"""quest.py: check a Meta Quest build, plan its upload to a testers' release channel, then upload exactly that.

    quest.py check APK [--last-version-code N] [--cert SHA256] [--json]
    quest.py plan  APK --channel alpha|beta|rc [--notes TEXT] [--draft] [--accept RULE] [--plan plan-quest.json]
    quest.py move  --from beta --to rc | --build-id ID --to rc  [--plan plan-quest.json]
    quest.py apply plan-quest.json [--wait]

``check``, ``plan`` and ``move`` reach no network: a plan is the dry run. Only ``apply`` contacts Meta, through Meta's
own command-line tool (``OVR_PLATFORM_UTIL``, else ``ovr-platform-util`` on PATH; never downloaded here). It refuses an
APK that changed since the plan, and the production channel always: releasing to the public is done in Meta's dashboard.

The app is ``--app-id``, ``META_APP_ID`` or ``app.ids.meta.appId`` in ``store-listing.json``; the age group is
``--age-group``, ``META_AGE_GROUP`` or ``stores.meta.ageGroup`` there. Neither is ever guessed. Credentials come only from
the environment: ``META_APP_SECRET`` or ``META_USER_TOKEN``.

Exit codes: 0 done; 1 a check error, or Meta's tool failed; 2 a refusal; 3 usage or environment.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import apk as apkfile  # noqa: E402
from appstores_lib import jsonio  # noqa: E402
from appstores_lib import png  # noqa: E402

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXIT_OK, EXIT_ERRORS, EXIT_REFUSED, EXIT_USAGE = 0, 1, 2, 3
AGE_GROUPS = ("TEENS_AND_ADULTS", "MIXED_AGES", "CHILDREN")
# What Meta's tools and dashboard call the public channel (names aren't case-sensitive).
PRODUCTION = ("store", "live", "production", "prod", "public")
TOOL_HELP = "https://developers.meta.com/vr/resources/publish-reference-platform-command-line-utility/"

Finding = collections.namedtuple("Finding", "id severity message source status")


class UsageError(Exception):
    """Exit 3 with this message."""


class Refused(Exception):
    """Exit 2 with this message."""


# -- the check ----------------------------------------------------------------------------------------------

def load_rules():
    """``{id: rule}`` from rules/quest-build.json."""
    data = jsonio.load(os.path.join(SKILL_DIR, "rules", "quest-build.json"))
    return collections.OrderedDict((r["id"], r) for r in data["rules"])


def check(info, size, last_code=None, cert=None):
    """Every finding on an APK (``apk.read``'s dict and its size)."""
    rules = load_rules()
    out = []

    def add(rid, value=None):
        r = rules["quest." + rid]
        severity = r["severity"] if r["status"] == "verified" else "warning"
        out.append(Finding(r["id"], severity, r["message"] % {"value": value}, r["source"], r["status"]))

    def outside(rid, value):
        r = rules["quest." + rid]
        return value is None or not r["min"] <= value <= r["max"]
    if size >= rules["quest.size"]["max"]:
        add("size", size)
    if "v2" not in info["schemes"]:
        add("signature.v2")
    if info["debugCert"]:
        add("signature.debug")
    if info["debuggable"]:
        add("debuggable")
    if info["abis"] and "arm64-v8a" not in info["abis"]:
        add("abi.arm64", ", ".join(info["abis"]))
    extra = [a for a in info["abis"] if a != "arm64-v8a"]
    if extra and "arm64-v8a" in info["abis"]:
        add("abi.extra", ", ".join(extra))
    if outside("min_sdk", info["minSdk"]):
        add("min_sdk", info["minSdk"])
    target = info["targetSdk"]
    if target is not None and 29 <= target <= rules["quest.target_sdk.existing"]["max"]:
        add("target_sdk.existing", target)
    elif outside("target_sdk" if info["immersive"] else "target_sdk.2d", target):
        add("target_sdk" if info["immersive"] else "target_sdk.2d", target)
    if info["installLocation"] != 0:
        add("install_location")
    if info["immersive"] and not info["features"].get("android.hardware.vr.headtracking"):
        add("headtracking")
    if not info["launchers"] or not all(info["launchers"]):
        add("recents")
    if info["immersive"] and any(o != 0 for o in info["orientations"]):
        add("orientation", ", ".join(str(o) for o in info["orientations"]))
    if not info["supportedDevices"]:
        add("supported_devices")
    own = "https://developers.meta.com/vr/resources/publish-content-updating/"
    if last_code is not None and (info["versionCode"] or 0) <= last_code:
        out.append(Finding("quest.version_code", "error", "has version code %s; the last upload's was %d, and each must be "
                           "higher" % (info["versionCode"], last_code), own, "verified"))
    if cert and cert.replace(":", "").lower() != info["certSha256"]:
        out.append(Finding("quest.signature.changed", "error", "is signed with %s, not the key given: Meta takes updates "
                           "signed as the first upload was" % info["certSha256"], own, "verified"))
    return out


def read_apk(path):
    """``apk.read`` with a usage error for a file that isn't one."""
    if not os.path.isfile(path):
        raise UsageError("no APK at %s" % path)
    try:
        return apkfile.read(path)
    except apkfile.ApkError as e:
        raise UsageError("%s %s" % (path, e))


def print_check(path, info, findings):
    """The build's facts, then what was found."""
    print("%s: %s %s (%s), %s, minSdk %s, targetSdk %s, signed with %s" % (
        os.path.basename(path), info["package"], info["versionName"], info["versionCode"],
        "immersive" if info["immersive"] else "2D", info["minSdk"], info["targetSdk"], info["certSha256"] or "nothing"))
    for f in findings:
        print("  %s: %s [%s]%s" % (f.severity, f.message, f.id, "" if f.status == "verified" else " (%s)" % f.status))
    print("Result: %d errors, %d warnings. The signature was found, not verified (apksigner verify does that)." % (
        len([f for f in findings if f.severity == "error"]), len([f for f in findings if f.severity == "warning"])))


# -- plans --------------------------------------------------------------------------------------------------

def refuse_production(channel):
    """Raise ``Refused`` for the public channel, whatever it's called."""
    words = channel.strip().lower().replace("(", " ").split()
    if not words or words[0] in PRODUCTION:
        raise Refused("%r is the public channel: on a published app, a build there goes out to everyone at once. This "
                      "uploads to testers' channels only (alpha, beta, rc or one you made); release from Meta's "
                      "dashboard" % channel)
    return channel.strip()


def setting(args, flag, env, config_path, what):
    """A flag, else an environment variable, else store-listing.json's value; a usage error when none says."""
    value = getattr(args, flag) or os.environ.get(env)
    if not value and os.path.isfile(args.config):
        node = jsonio.load(args.config)
        for key in config_path.split("."):
            node = node.get(key) if isinstance(node, dict) else None
        value = node
    if not value:
        raise UsageError("%s isn't set: ask the user, then pass --%s, or set %s or %s in %s" % (
            what, flag.replace("_", "-"), env, config_path, args.config))
    return str(value)


def base_plan(args, kind):
    """What every plan has: the app and the age group."""
    app_id = setting(args, "app_id", "META_APP_ID", "app.ids.meta.appId", "the app's id")
    if not app_id.isdigit():
        raise UsageError("the app's id is a number (the dashboard's API page), not %r" % app_id)
    age = setting(args, "age_group", "META_AGE_GROUP", "stores.meta.ageGroup", "the age group")
    if age not in AGE_GROUPS:
        raise UsageError("the age group is one of %s, not %r" % (", ".join(AGE_GROUPS), age))
    return collections.OrderedDict([("version", 1), ("store", "meta"), ("kind", kind), ("appId", app_id),
                                    ("ageGroup", age)])


def write_plan(args, plan):
    """Write the plan and say what it would do."""
    jsonio.dump(plan, args.plan)
    print("\nPlan (%s): nothing was sent." % args.plan)
    for line in describe(plan):
        print("  " + line)
    print("To do it, when the user says so: quest.py apply %s" % args.plan)


def describe(plan):
    """A plan in words."""
    if plan["kind"] == "move":
        what = "build %s" % plan["buildId"] if plan.get("buildId") else "the latest build in %s" % plan["from"]
        lines = ["Put %s in the %s channel of app %s." % (what, plan["channel"], plan["appId"])]
    else:
        lines = ["Upload %s (%s %s, version code %s) to the %s channel of app %s%s." % (
            os.path.basename(plan["apk"]), plan["package"], plan["versionName"], plan["versionCode"], plan["channel"],
            plan["appId"], ", as a draft" if plan["draft"] else "")]
        if not plan["draft"]:
            lines.append("Everyone in that channel gets it as an update.")
        lines.append("Notes: %s" % (plan["notes"] or "none"))
        if plan["accepted"]:
            lines.append("Errors accepted by the user: %s" % ", ".join(plan["accepted"]))
    lines.append("Age group declared to Meta: %s" % plan["ageGroup"])
    return lines


def cmd_check(args):
    info = read_apk(args.apk)
    findings = check(info, os.path.getsize(args.apk), args.last_version_code, args.cert)
    if args.json:
        print(json.dumps({"apk": info, "findings": [f._asdict() for f in findings]}, indent=2))
    else:
        print_check(args.apk, info, findings)
    return EXIT_ERRORS if any(f.severity == "error" for f in findings) else EXIT_OK


def cmd_plan(args):
    channel = refuse_production(args.channel)
    info = read_apk(args.apk)
    findings = check(info, os.path.getsize(args.apk), args.last_version_code, args.cert)
    print_check(args.apk, info, findings)
    errors = [f.id for f in findings if f.severity == "error"]
    left = [e for e in errors if e not in args.accept]
    if left:
        print("Not planned: fix the build. If the user decides one doesn't apply: --accept %s" % left[0])
        return EXIT_ERRORS
    plan = base_plan(args, "upload")
    plan.update([("channel", channel), ("apk", os.path.abspath(args.apk)), ("sha256", png.sha256(args.apk)),
                 ("package", info["package"]), ("versionName", info["versionName"]),
                 ("versionCode", info["versionCode"]), ("certSha256", info["certSha256"]), ("notes", args.notes),
                 ("draft", args.draft), ("accepted", errors)])
    write_plan(args, plan)
    return EXIT_OK


def cmd_move(args):
    channel = refuse_production(args.to)
    plan = base_plan(args, "move")
    plan.update([("channel", channel), ("from", args.source), ("buildId", args.build_id)])
    write_plan(args, plan)
    return EXIT_OK


# -- applying -----------------------------------------------------------------------------------------------

def find_tool():
    """Meta's command-line tool."""
    given = os.environ.get("OVR_PLATFORM_UTIL")
    tool = given if given and os.path.isfile(given) else None if given else shutil.which("ovr-platform-util")
    if not tool:
        raise UsageError("Meta's command-line tool isn't %s: get ovr-platform-util from %s and put it on PATH, or set "
                         "OVR_PLATFORM_UTIL" % ("at OVR_PLATFORM_UTIL" if given else "installed", TOOL_HELP))
    return tool


def credential():
    """``(flag, value)`` from the environment."""
    for flag, env in (("--app-secret", "META_APP_SECRET"), ("--token", "META_USER_TOKEN")):
        if os.environ.get(env):
            return flag, os.environ[env]
    raise UsageError("set META_APP_SECRET (the dashboard's API page) or META_USER_TOKEN in the environment")


def command(plan, wait=False):
    """The tool's arguments for a plan, without the credential."""
    common = ["--app-id", plan["appId"], "--age-group", plan["ageGroup"]]
    if plan["kind"] == "move":
        which = ["--build-id", plan["buildId"]] if plan.get("buildId") else ["--source-channel", plan["from"]]
        return ["set-release-channel-build"] + common + which + ["--destination-channel", plan["channel"]]
    args = ["upload-quest-build"] + common + ["--apk", plan["apk"], "--channel", plan["channel"],
                                              "--disable-progress-bar"]
    if plan["notes"]:
        args += ["--notes", plan["notes"]]
    return args + ["--draft"] * bool(plan["draft"]) + ["--wait-for-postprocessing"] * bool(wait)


def cmd_apply(args):
    plan = jsonio.load(args.plan)
    if not isinstance(plan, dict) or plan.get("version") != 1 or plan.get("store") != "meta" \
            or plan.get("kind") not in ("upload", "move"):
        raise UsageError("%s isn't a plan quest.py wrote" % args.plan)
    refuse_production(str(plan.get("channel") or ""))
    if plan.get("ageGroup") not in AGE_GROUPS:
        raise Refused("the plan has no age group: plan again")
    if plan["kind"] == "upload":
        if not os.path.isfile(plan["apk"]):
            raise Refused("%s is gone: plan again" % plan["apk"])
        if png.sha256(plan["apk"]) != plan["sha256"]:
            raise Refused("the APK changed since the plan: plan again and show the user the new one")
    flag, secret = credential()
    tool = find_tool()
    for line in describe(plan):
        print(line)
    run = command(plan, args.wait)
    print("$ ovr-platform-util %s %s ***" % (" ".join(run), flag), flush=True)
    # Meta's tool takes the credential only as an argument (its --config can't read a file in 211.0.0), so other
    # processes of this machine can see it while it runs. It's never printed.
    proc = subprocess.Popen([tool] + run + [flag, secret], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True, errors="replace")
    for line in proc.stdout:
        print(line.rstrip("\n").replace(secret, "***"), flush=True)
    code = proc.wait()
    if code:
        print("Meta's tool failed (exit %d): its message is above. Check the dashboard before trying again: the build may "
              "have arrived." % code)
        return EXIT_ERRORS
    print("Done. Testers are invited in the dashboard (Distribution > Release Channels).")
    return EXIT_OK


# -- the command line ---------------------------------------------------------------------------------------

def parser():
    """The argument parser."""
    p = argparse.ArgumentParser(prog="quest.py", description="Check, plan and upload Meta Quest builds for testers.")
    sub = p.add_subparsers(dest="command")

    def build(q):
        q.add_argument("apk")
        q.add_argument("--last-version-code", type=int, help="the last upload's: this one must be higher")
        q.add_argument("--cert", help="the SHA-256 of the certificate the first upload was signed with")

    def target(q):
        q.add_argument("--app-id")
        q.add_argument("--age-group", help=", ".join(AGE_GROUPS))
        q.add_argument("--config", default="store-listing.json")
        q.add_argument("--plan", default="plan-quest.json")
    c = sub.add_parser("check", help="check an APK against what Meta asks of a build (offline)")
    build(c)
    c.add_argument("--json", action="store_true")
    u = sub.add_parser("plan", help="the dry run: check, and write what would be uploaded (offline)")
    build(u)
    target(u)
    u.add_argument("--channel", required=True, help="alpha, beta, rc or a channel you made; never production")
    u.add_argument("--notes", help="release notes, shown to the testers")
    u.add_argument("--draft", action="store_true", help="upload it without giving it to the channel")
    u.add_argument("--accept", action="append", default=[], metavar="RULE", help="go ahead despite this error, by the "
                                                                                 "user's choice")
    m = sub.add_parser("move", help="the dry run of putting a build in another channel (offline)")
    which = m.add_mutually_exclusive_group(required=True)
    which.add_argument("--from", dest="source", help="the channel whose latest build to use")
    which.add_argument("--build-id")
    m.add_argument("--to", required=True)
    target(m)
    a = sub.add_parser("apply", help="do exactly what a plan says (contacts Meta)")
    a.add_argument("plan")
    a.add_argument("--wait", action="store_true", help="wait for Meta's checks on the build")
    return p


def main(argv=None):
    """Run a subcommand; return its exit code."""
    p = parser()
    try:
        args = p.parse_args(argv)
    except SystemExit as e:
        return EXIT_OK if e.code in (0, None) else EXIT_USAGE
    if not args.command:
        p.print_help()
        return EXIT_USAGE
    try:
        return {"check": cmd_check, "plan": cmd_plan, "move": cmd_move, "apply": cmd_apply}[args.command](args)
    except Refused as e:
        sys.stderr.write("quest.py %s: refused: %s\n" % (args.command, e))
        return EXIT_REFUSED
    except (UsageError, jsonio.JsonError) as e:
        sys.stderr.write("quest.py %s: %s\n" % (args.command, e))
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
