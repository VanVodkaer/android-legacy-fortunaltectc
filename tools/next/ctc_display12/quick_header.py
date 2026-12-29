#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Initialize the signal icon list in our LineageOS 19.1 SystemUI build."""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

ORIGINAL = "47c56dc00e412be3ac9a63e6e931a8413104d8b9e6d4ccb31cc82a6a3e1d8433"
CERT = "c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8"
FILE = "com/android/systemui/qs/QuickStatusBarHeader.smali"
SOURCE = "frameworks/base/packages/SystemUI/src/com/android/systemui/qs/QuickStatusBarHeader.java"
SOURCE_HASH = "95caab5fab6e9ec35593c70e6d2c77383b7d02cec37558e62f07629a0f1cea50"
COMPILERS = {
    "baksmali": "9b821ea330526f97231888402664b50617b81561e8b2d6bc21c55c358bc8440f",
    "smali": "b8f790266a640a0de35391dc91fc12c7519ae4c5501f12496b138003fe4631ef",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*cmd):
    process = subprocess.run(cmd, capture_output=True, timeout=160)
    check(not process.returncode, process.stderr.decode("utf8", "replace")[-900:])
    return process.stdout.decode("utf8", "replace")


# The original C4.3 release used two smali workers. dexlib2 stores some
# equally ranked items in insertion order. With a single worker, exactly
# 25 adjacent pairs appear in the other order. Restore only their order
# and relocate the corresponding references before disassembly and signing.
ASSEMBLED = "d0e83b9a19df00097357142267cdbd4f95b548d54e583fc569679470bc838e20"
RELEASE_DEX = "326eaf8b1ad3668a7010e07d78e86ca0aa0ff46afc83fc19816d904bda4c5a9b"
RELEASE_APK = "2e87378a50f4308c54ea93ed3034002f18e10c2697689827575702b10b316555"


def release_layout(raw):
    """Reproduce C4.3's item order for the pinned classes.dex only."""
    if sha(raw) == RELEASE_DEX:
        return raw
    check(sha(raw) == ASSEMBLED, "unexpected single-worker DEX")
    data = bytearray(raw)
    u32 = struct.Struct("<I")

    def read(pos):
        return u32.unpack_from(data, pos)[0]

    def relocate(pos, table):
        offset = read(pos)
        if offset:
            u32.pack_into(data, pos, table[offset])

    map_off = read(52)
    sections = {}
    for i in range(read(map_off)):
        kind, count, start = struct.unpack_from("<H2xII", data, map_off + 4 + 12 * i)
        sections[kind] = (count, start)

    def lists(kind, width):
        count, pos = sections[kind]
        for _ in range(count):
            yield pos
            pos = (pos + 4 + width * read(pos) + 3) & ~3

    def reorder(offsets, stop, pairs):
        # Indices refer to whole items, never individual code bytes.
        items = list(zip(offsets, offsets[1:] + [stop]))
        for i in pairs:
            items[i], items[i + 1] = items[i + 1], items[i]
        pos = offsets[0]
        locations = {}
        for begin, end in items:
            locations[begin] = pos
            data[pos:pos + end - begin] = raw[begin:end]
            pos += end - begin
        check(pos == stop, "DEX section length")
        return locations

    types = reorder(list(lists(0x1001, 2)), sections[0x2005][1], (6698,))
    for kind, stride, field in ((0x0003, 12, 8), (0x0006, 32, 12)):
        count, pos = sections[kind]
        for i in range(count):
            relocate(pos + stride * i + field, types)

    sets = list(lists(0x1003, 4))
    # This build has no unreferenced annotation items. Their sorted offsets
    # give exact item boundaries without parsing encoded annotation values.
    offsets = sorted({read(s + 4 + i * 4) for s in sets for i in range(read(s))})
    check((len(offsets), offsets[0]) == sections[0x2004], "annotation boundaries")
    annotations = reorder(offsets, sets[0], (
        539, 2602, 3275, 3349, 3994, 4002, 5473, 5734, 6410, 6805, 6991, 8508, 10126,
    ))
    moved = reorder(sets, sections[0x1002][1], (
        511, 1043, 3069, 3135, 5332, 5958, 6302, 6460, 7074, 7910, 9776,
    ))
    for pos in moved.values():
        for i in range(read(pos)):
            relocate(pos + 4 + i * 4, annotations)
    for pos in lists(0x1002, 4):
        for i in range(read(pos)):
            relocate(pos + 4 + i * 4, moved)
    count, pos = sections[0x2006]
    for _ in range(count):
        relocate(pos, moved)
        fields, methods, params = struct.unpack_from("<III", data, pos + 4)
        pos += 16
        for i in range(fields + methods):
            relocate(pos + 8 * i + 4, moved)
        # Parameter annotations reference a list whose location is unchanged.
        pos += 8 * (fields + methods + params)
    check(pos == sections[0x2003][1], "annotation directory length")
    data[12:32] = hashlib.sha1(data[32:]).digest()
    u32.pack_into(data, 8, zlib.adler32(data[12:]))
    check(sha(data) == RELEASE_DEX, "C4.3 DEX layout")
    return bytes(data)


def patch(text):
    signature = ".method public constructor <init>(Landroid/content/Context;Landroid/util/AttributeSet;)V"
    check(text.count(signature) == 1, "expected one constructor")
    start = text.index(signature)
    end = text.index(".end method", start)
    method = text[start:end]
    anchor = "    .line 121\n    const-class p1, Lcom/android/systemui/plugins/ActivityStarter;"
    check(method.count(anchor) == 1 and "mRssiIgnoredSlots" not in method, "original constructor")
    init = (
        "    invoke-static {}, Ljava/util/Collections;->emptyList()Ljava/util/List;\n\n"
        "    move-result-object p1\n\n"
        "    iput-object p1, p0, Lcom/android/systemui/qs/QuickStatusBarHeader;"
        "->mRssiIgnoredSlots:Ljava/util/List;\n\n"
    )
    return text[:start] + method.replace(anchor, init + anchor) + text[end:]


def compare_classes(original, result, before, after, revised):
    """Allow only the requested constructor edit and omitted VM defaults."""
    check(before.keys() == after.keys(), "all classes present")
    changed = {name for name in before if before[name] != after[name]}
    check(FILE in changed and len(changed) < len(before), "expected assembly output")
    check((result / FILE).read_text() == revised, "only one constructor change")
    defaults = {}
    for name in sorted(changed - {FILE}):
        old = (original / name).read_text().splitlines()
        new = (result / name).read_text().splitlines()
        check(len(old) == len(new), "line count " + name)
        pairs = [(u, v) for u, v in zip(old, new) if u != v]
        for u, v in pairs:
            value = u.rsplit(" = ", 1)[-1]
            check(u.startswith(".field ") and " static " in u and u == v + " = " + value,
                  "field only " + name)
            key = v.rsplit(":", 1)[-1]
            check((key, value) in (("I", "0x0"), ("Z", "false"))
                  or (key.startswith(("L", "[")) and value == "null"), "typed default " + name)
        defaults[name] = len(pairs)
    return defaults


def payload(name):
    return not re.fullmatch(r"META-INF/(?:CERT\.(?:RSA|SF)|MANIFEST.MF)", name)


def rebuild_apk(source, unsigned, classes):
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(unsigned, "x") as dest:
        check(src.testzip() is None, "invalid input ZIP")
        check([n for n in src.namelist() if n.endswith(".dex")] == ["classes.dex", "classes2.dex"],
              "both DEX files")
        for item in src.infolist():
            if payload(item.filename):
                entry = copy.copy(item)
                entry.extra = b""
                content = classes if entry.filename == "classes.dex" else src.read(item.filename)
                dest.writestr(entry, content, compresslevel=9)


def verify_apk(source, signed, classes):
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(signed) as dest:
        check(dest.testzip() is None, "invalid signed ZIP")
        check(set(filter(payload, src.namelist())) == set(filter(payload, dest.namelist())),
              "APK entries")
        for item in src.infolist():
            name = item.filename
            if payload(name):
                check(item.compress_type == dest.getinfo(name).compress_type, "ZIP storage")
                check(dest.read(name) == (classes if name == "classes.dex" else src.read(name)), name)


def build(data, root):
    check(os.getuid() != 0 and sha(data) == ORIGINAL, "SystemUI input")
    source = (root / SOURCE).read_bytes()
    check(sha(source) == SOURCE_HASH and b"private List<String> mRssiIgnoredSlots;" in source,
          "pinned source")
    sdk = root / "prebuilts/sdk/tools/linux"
    java = root / "prebuilts/jdk/jdk11/linux-x86/bin/java"
    sm = root / "prebuilts/extract-tools/common/smali"
    signer = sdk / "lib/apksigner.jar"
    keys = root / "build/make/target/product/security"
    for name, expected in COMPILERS.items():
        check(sha((sm / (name + ".jar")).read_bytes()) == expected, "Android tree compiler")

    def check_cert(apk):
        report = run(java, "-jar", signer, "verify", "--print-certs", apk)
        check(re.findall(r"Signer #\d+ certificate SHA-256 digest: ([0-9a-f]+)", report) == [CERT],
              "AOSP test certificate")

    def disassemble(dex, out):
        run(java, "-Xmx1600m", "-jar", sm / "baksmali.jar", "disassemble", "--api", "28",
            "--jobs", "1", "--sequential-labels", "-o", out, dex)
        return {p.relative_to(out).as_posix(): sha(p.read_bytes()) for p in out.rglob("*.smali")}

    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="ctc-sysui-") as tmp:
        work = Path(tmp)
        apk = work / "in.apk"
        apk.write_bytes(data)
        check_cert(apk)
        with zipfile.ZipFile(apk) as archive:
            primary = archive.read("classes.dex")
            secondary = archive.read("classes2.dex")
        check(sha(primary) == "56a7e1cd3110f27ca54fa5aabad73fc3ff385ad98efc3fd9257b63fbfbca2652"
              and sha(secondary) == "9642c9e4b9c0298175aa27f06a3486394bec9b10baf8dbcf96e8e3d93c4e9dbc",
              "exact dex files")
        src = work / "src"
        original = work / "primary.dex"
        original.write_bytes(primary)
        before = disassemble(original, src)
        item = src / FILE
        check(len(before) > 1000 and item.is_file(), "class set")
        revised = patch(item.read_text())
        item.write_text(revised)

        dex = work / "classes.dex"
        run(java, "-Xmx1600m", "-jar", sm / "smali.jar", "assemble", "--api", "28",
            "--jobs", "1", src, "-o", dex)
        raw = dex.read_bytes()
        check(raw[:8] == b"dex\n039\0", "DEX format")
        classes = release_layout(raw)
        dex.write_bytes(classes)
        result = work / "verify"
        after = disassemble(dex, result)
        defaults = compare_classes(src, result, before, after, revised)

        unsigned, aligned, signed = [work / name for name in ("unsigned.apk", "aligned.apk", "signed.apk")]
        rebuild_apk(apk, unsigned, classes)
        run(sdk / "bin/zipalign", "-f", "4", unsigned, aligned)
        run(java, "-jar", signer, "sign", "--key", keys / "platform.pk8",
            "--cert", keys / "platform.x509.pem", "--v1-signer-name", "CERT",
            "--v4-signing-enabled", "false", "--out", signed, aligned)
        check_cert(signed)
        run(sdk / "bin/zipalign", "-c", "4", signed)
        verify_apk(apk, signed, classes)
        output = signed.read_bytes()
        check(sha(output) == RELEASE_APK, "C4.3 signed SystemUI")
        return output, dict(
            original=ORIGINAL, current=sha(output), source=SOURCE_HASH, signer=CERT,
            classes=len(after), changed=[FILE], omitted_default_fields=defaults,
            method="QuickStatusBarHeader.<init>", null_fallback="empty list",
            secondary_dex=sha(secondary), code_before=before[FILE], code_after=after[FILE],
            resources_identical=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Original SystemUI.apk")
    parser.add_argument("output", type=Path, nargs="?", help="New directory for APK and report")
    args = parser.parse_args()
    check(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    if args.output:
        check(not args.output.exists() and not args.output.is_symlink(), "new output directory required")
    apk, report = build(args.source.read_bytes(), Path(os.environ["TOP12"]))
    print(json.dumps(report, sort_keys=True))
    if args.output:
        args.output.mkdir()
        (args.output / "SystemUI.apk").write_bytes(apk)
        (args.output / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR {exc}")
