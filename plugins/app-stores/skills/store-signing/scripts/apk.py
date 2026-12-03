"""apk.py: what's in an APK, read from the file alone: its manifest (binary XML), its native code and its signing block.

``read(path) -> dict``: ``package``, ``versionCode``, ``versionName``, ``minSdk``, ``targetSdk``, ``installLocation``,
``debuggable``, ``features`` (``{name: required}``), ``immersive`` (an activity in the VR category), ``launchers``
(the launch activities' ``excludeFromRecents``), ``orientations`` (their ``screenOrientation``), ``supportedDevices``, ``abis``, ``schemes`` (the signing schemes in the
signing block: ``v2``, ``v3``), ``certSha256`` (the first signer's certificate) and ``debugCert``.

The signature is found, not verified (``apksigner verify`` does that). Stdlib only.
"""

from __future__ import annotations

import hashlib
import struct
import zipfile

# The attributes' resource ids: their names may be stripped from a manifest, their ids never are.
ATTRS = {0x01010003: "name", 0x01010024: "value", 0x0101000F: "debuggable", 0x0101020C: "minSdkVersion",
         0x01010270: "targetSdkVersion", 0x0101021B: "versionCode", 0x0101021C: "versionName",
         0x010102B7: "installLocation", 0x0101028E: "required", 0x01010017: "excludeFromRecents",
         0x0101001E: "screenOrientation"}
SCHEMES = {0x7109871A: "v2", 0xF05368C0: "v3", 0x1B93AD61: "v3.1"}
VR_CATEGORY = "com.oculus.intent.category.VR"


class ApkError(Exception):
    """The file isn't an APK this can read."""


def _pool(data, at):
    """A string pool chunk's strings."""
    count, _styles, flags, start = struct.unpack_from("<IIII", data, at + 8)
    header = struct.unpack_from("<H", data, at + 2)[0]
    utf8 = bool(flags & 0x100)
    out = []
    for i in range(count):
        p = at + start + struct.unpack_from("<I", data, at + header + 4 * i)[0]
        if utf8:
            for _ in range(2):      # the length in characters, then in bytes: one byte each, or two with the top bit set
                n = data[p]
                p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | data[p]
                    p += 1
            out.append(data[p:p + n].decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", data, p)[0]
            p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
                p += 2
            out.append(data[p:p + 2 * n].decode("utf-16-le", "replace"))
    return out


def elements(data):
    """A binary XML file's elements, in order: ``(depth, tag, {attribute: value})``."""
    if len(data) < 8 or struct.unpack_from("<H", data, 0)[0] != 0x0003:
        raise ApkError("AndroidManifest.xml isn't binary XML")
    strings, resmap, out, depth = [], [], [], 0
    at = struct.unpack_from("<H", data, 2)[0]
    while at + 8 <= len(data):
        kind, header, size = struct.unpack_from("<HHI", data, at)
        if size < 8:
            break
        if kind == 0x0001:
            strings = _pool(data, at)
        elif kind == 0x0180:
            resmap = struct.unpack_from("<%dI" % ((size - header) // 4), data, at + header)
        elif kind == 0x0102:
            tag, start, each, count = struct.unpack_from("<4xIHHH", data, at + header)
            attrs = {}
            for i in range(count):
                _ns, name, raw, _sz, vtype, value = struct.unpack_from("<IIiHxBI", data, at + header + start + each * i)
                key = ATTRS.get(resmap[name]) if name < len(resmap) else strings[name]
                if key is None:
                    continue
                if vtype == 0x03:
                    attrs[key] = strings[value]
                elif vtype == 0x12:
                    attrs[key] = bool(value)
                elif vtype in (0x10, 0x11):
                    attrs[key] = value
                elif vtype == 0x01:
                    attrs[key] = None       # a resource: not resolved
                elif raw >= 0:
                    attrs[key] = strings[raw]
            out.append((depth, strings[tag], attrs))
            depth += 1
        elif kind == 0x0103:
            depth -= 1
        at += size
    return out


def signing_block(path):
    """``{id: value}`` of the APK Signing Block's pairs (``{}`` when there's none)."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        tail = min(size, 65557)
        f.seek(size - tail)
        end = f.read(tail)
        at = end.rfind(b"PK\x05\x06")
        if at < 0:
            raise ApkError("not a ZIP file")
        directory = struct.unpack_from("<I", end, at + 16)[0]
        if directory < 32:
            return {}
        f.seek(directory - 24)
        length, magic = struct.unpack("<Q16s", f.read(24))
        if magic != b"APK Sig Block 42" or length + 8 > directory or length < 24:
            return {}
        f.seek(directory - length)
        block = f.read(length - 24)
    out, p = {}, 0
    while p + 12 <= len(block):
        n, ident = struct.unpack_from("<QI", block, p)
        if n < 4 or p + 8 + n > len(block):
            break
        out[ident] = block[p + 12:p + 8 + n]
        p += 8 + n
    return out


def _part(data, at=0):
    """A length-prefixed part: ``(its bytes, where the next one starts)``."""
    n = struct.unpack_from("<I", data, at)[0]
    return data[at + 4:at + 4 + n], at + 4 + n


def first_cert(scheme_value):
    """The first signer's certificate (DER) in a v2 or v3 signature block, or None."""
    try:
        signers, _ = _part(scheme_value)
        signer, _ = _part(signers)
        signed, _ = _part(signer)
        _digests, at = _part(signed)
        certs, _ = _part(signed, at)
        return _part(certs)[0] or None
    except struct.error:
        return None


def read(path):
    """What's in the APK at ``path`` (the module's docstring lists it)."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "AndroidManifest.xml" not in names:
                raise ApkError("has no AndroidManifest.xml%s" % (
                    " (an app bundle? Meta takes APKs)" if "BundleConfig.pb" in names else ""))
            tree = elements(z.read("AndroidManifest.xml"))
    except (zipfile.BadZipFile, struct.error, IndexError) as e:
        raise ApkError("can't be read as an APK: %s" % e)
    out = {"package": None, "versionCode": None, "versionName": None, "minSdk": None, "targetSdk": None,
           "installLocation": None, "debuggable": False, "features": {}, "immersive": False, "launchers": [], "orientations": [],
           "supportedDevices": None}
    activity, actions = None, []

    def close():
        if activity is not None and "android.intent.action.MAIN" in actions:
            out["launchers"].append(bool(activity.get("excludeFromRecents")))
            out["orientations"].append(activity.get("screenOrientation"))
    for _, tag, a in tree:
        if tag == "manifest":
            out.update(package=a.get("package"), versionCode=a.get("versionCode"), versionName=a.get("versionName"),
                       installLocation=a.get("installLocation"))
        elif tag == "uses-sdk":
            out.update(minSdk=a.get("minSdkVersion"), targetSdk=a.get("targetSdkVersion"))
        elif tag == "uses-feature" and a.get("name"):
            out["features"][a["name"]] = a.get("required") is not False
        elif tag == "application":
            out["debuggable"] = bool(a.get("debuggable"))
        elif tag in ("activity", "activity-alias"):
            close()
            activity, actions = a, []
        elif tag in ("service", "receiver", "provider"):
            close()
            activity, actions = None, []
        elif tag == "action":
            actions.append(a.get("name"))
        elif tag == "category" and a.get("name") == VR_CATEGORY:
            out["immersive"] = True
        elif tag == "meta-data" and a.get("name") == "com.oculus.supportedDevices":
            out["supportedDevices"] = a.get("value")
    close()
    out["abis"] = sorted(set(n.split("/")[1] for n in names if n.startswith("lib/") and n.count("/") == 2))
    block = signing_block(path)
    out["schemes"] = sorted(name for ident, name in SCHEMES.items() if ident in block)
    cert = next((c for c in (first_cert(block[i]) for i in SCHEMES if i in block) if c), None)
    out["certSha256"] = hashlib.sha256(cert).hexdigest() if cert else None
    out["debugCert"] = bool(cert and b"Android Debug" in cert)
    return out
