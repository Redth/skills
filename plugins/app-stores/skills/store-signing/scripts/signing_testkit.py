"""Helpers for store-signing's tests: an APK made from scratch (binary manifest, native code, signing block) and a fake
of Meta's command-line tool that records its arguments. Nothing here is a real app, key or account."""

from __future__ import annotations

import io
import os
import stat
import struct
import sys
import zipfile

IDS = {"name": 0x01010003, "value": 0x01010024, "debuggable": 0x0101000F, "minSdkVersion": 0x0101020C,
       "targetSdkVersion": 0x01010270, "versionCode": 0x0101021B, "versionName": 0x0101021C,
       "installLocation": 0x010102B7, "required": 0x0101028E, "excludeFromRecents": 0x01010017,
       "screenOrientation": 0x0101001E}


def axml(tree):
    """Binary XML for ``(tag, {attribute: value}, [children])``."""
    strings = list(IDS)

    def ref(s):
        if s not in strings:
            strings.append(s)
        return strings.index(s)
    body = []

    def walk(node):
        tag, attrs, children = node
        packed = b""
        for key, value in attrs.items():
            if isinstance(value, bool):
                raw, kind, data = -1, 0x12, 0xFFFFFFFF if value else 0
            elif isinstance(value, int):
                raw, kind, data = -1, 0x10, value
            else:
                raw = data = ref(value)
                kind = 0x03
            packed += struct.pack("<IIiHBBI", 0xFFFFFFFF, ref(key), raw, 8, 0, kind, data)
        body.append(struct.pack("<HHIII", 0x0102, 16, 36 + len(packed), 1, 0xFFFFFFFF) + struct.pack(
            "<IIHHHHHH", 0xFFFFFFFF, ref(tag), 20, 20, len(attrs), 0, 0, 0) + packed)
        for c in children:
            walk(c)
        body.append(struct.pack("<HHIIIII", 0x0103, 16, 24, 1, 0xFFFFFFFF, 0xFFFFFFFF, ref(tag)))
    walk(tree)
    offsets, data = b"", b""
    for s in strings:
        offsets += struct.pack("<I", len(data))
        data += struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\0\0"
    data += b"\0" * (-len(data) % 4)
    start = 28 + len(offsets)
    pool = struct.pack("<HHIIIIII", 0x0001, 28, start + len(data), len(strings), 0, 0, start, 0) + offsets + data
    ids = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(IDS)) + struct.pack("<%dI" % len(IDS), *IDS.values())
    rest = pool + ids + b"".join(body)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(rest)) + rest


def part(*items):
    """Length-prefixed parts, joined."""
    return b"".join(struct.pack("<I", len(i)) + i for i in items)


def write_apk(path, code=12, min_sdk=32, target=34, location=0, debuggable=False, vr=True, tracking=True, recents=True,
              devices="quest3|quest3s", abis=("arm64-v8a",), cert=b"a made-up certificate", scheme=0x7109871A, orientation=0):
    """An APK that passes every check, unless told otherwise."""
    category = [("category", {"name": "com.oculus.intent.category.VR"}, [])] if vr else []
    activity = ("activity", {"name": ".Main", "excludeFromRecents": recents, "screenOrientation": orientation}, [
        ("intent-filter", {}, [("action", {"name": "android.intent.action.MAIN"}, [])] + category)])
    meta = [("meta-data", {"name": "com.oculus.supportedDevices", "value": devices}, [])] if devices else []
    features = [("uses-feature", {"name": "android.hardware.vr.headtracking", "required": True}, [])] if tracking else []
    manifest = axml(("manifest", {"package": "com.example.samplerecipes", "versionCode": code, "versionName": "1.2",
                                  "installLocation": location}, features + [
        ("uses-sdk", {"minSdkVersion": min_sdk, "targetSdkVersion": target}, []),
        ("application", {"debuggable": debuggable}, meta + [activity])]))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("AndroidManifest.xml", manifest)
        for a in abis:
            z.writestr("lib/%s/libmain.so" % a, b"\x7fELF")
    raw = buf.getvalue()
    end = raw.rfind(b"PK\x05\x06")
    directory = struct.unpack_from("<I", raw, end + 16)[0]
    block = b""
    if scheme:
        value = part(part(part(part(b"", part(cert)))))      # signers > signer > signed data > digests, certificates
        pair = struct.pack("<QI", len(value) + 4, scheme) + value
        size = len(pair) + 24
        block = struct.pack("<Q", size) + pair + struct.pack("<Q", size) + b"APK Sig Block 42"
    raw = raw[:directory] + block + raw[directory:end + 16] + struct.pack("<I", directory + len(block)) + raw[end + 20:]
    with open(path, "wb") as f:
        f.write(raw)
    return path


def fake_tool(folder, code=0):
    """A stand-in for ovr-platform-util: writes its arguments to ``called.txt`` and prints them, secret and all."""
    path = os.path.join(folder, "ovr-platform-util")
    with open(path, "w", encoding="utf-8") as f:
        f.write("#!%s\nimport sys\nopen(%r, 'w').write('\\n'.join(sys.argv[1:]))\nprint('got', sys.argv[1:])\n"
                "sys.exit(%d)\n" % (sys.executable, os.path.join(folder, "called.txt"), code))
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path
