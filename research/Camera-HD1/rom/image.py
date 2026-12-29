#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Create a new offline system image with exactly the two HD1 libraries and a channel tag."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build import PAIR, ORIGINAL, check, check_files, sha, verify

LENGTH = 1468006400
PARENT = "255f6e511806fafe634fec4faba05ae4da74288b4af723fa9ff5ed239da6c18b"
RESULT = "028b2efb46a06036258f23462aefc37e730cf8254f9d33005467504cfa5212fa"
VERSION = "C4.4-HD1"
PROP = "/system/build.prop"
PROP_HASH = "02c96cc6266687a810ad251006289f5a3df840e48bec7197324be807e4b623e2"
PINS = {
    "vendor/lib/hw/camera.vendor.msm8916.so": "f0562ec34aca02887d3b58675d1bedb1591a62594ccf4f535b6d014849cb7ca5",
    "vendor/lib/libOmxVenc.so": "03dbdd466548a6861d5bdbcead30c22c8b6f10c8333586af8b72d982bcfe309d",
    "vendor/etc/media_codecs.xml": "fb8226a3e7d58d7d88828eae4966adc2a6e3da3c1a7f36fdd4d857488e259963",
    "vendor/etc/media_profiles_V1_0.xml": "7c0ccb31fc7601223fc71c37348eba7526091002b7d285ed4568b046ca3dcd3d",
    "lib/libhwui.so": "5f1be984255b26a094931fc797c2ae508a310f643603f43ef4fd76baaf4200cb",
}
VENDOR_LABEL = ("100644", "0", "0", b"u:object_r:vendor_file:s0\0")
PROP_LABEL = ("100600", "0", "0", b"u:object_r:system_file:s0\0")


def member(fs, name, expected):
    data = fs.read(name)
    check(hashlib.sha256(data).hexdigest() == expected, name)
    return data


def make(repo, parent, pair, folder):
    check(os.getuid() != 0 and parent.is_file() and parent.resolve() == parent and
          parent.stat().st_size == LENGTH and sha(parent) == PARENT, "exact C4.4 raw file required")
    check(not folder.exists() and not folder.is_symlink() and folder.resolve() == folder
          and folder.parent.is_dir(), "new folder required")
    check_files(pair, PAIR)
    sys.path.insert(0, str(repo / "tools"))
    from raw_ext4 import Ext4
    ref = Ext4(parent)
    props = member(ref, PROP, PROP_HASH)
    old = b"ro.ctc.channel=12L-C4.4\n"
    check(ref.meta(PROP) == PROP_LABEL and props.count(old) == 1, "base channel")
    new_props = props.replace(old, b"ro.ctc.channel=12L-C4.4-HD1\n")
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        base = Path(temp)
        for name, digest in ORIGINAL.items():
            target = base / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(member(ref, "/system/" + name, digest))
        proof = verify(base, pair)
    for name in PAIR:
        check(ref.meta("/system/" + name) == VENDOR_LABEL, "unexpected camera label")
    for name, digest in PINS.items():
        member(ref, "/system/" + name, digest)

    folder.mkdir(mode=0o700)
    image = folder / "system.img"
    with parent.open("rb") as src, image.open("xb") as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)
    check(sha(image) == PARENT and image.stat().st_nlink == 1, "copy verification")
    fs = Ext4(image, readonly=False)
    for name in PAIR:
        fs.replace("/system/" + name, (pair / name).read_bytes())
    fs.replace(PROP, new_props)
    changed = ["/system/" + path for path in PAIR] + [PROP]
    check([edit["file"] for edit in fs.edits] == changed, "unexpected edits")
    subprocess.run(["e2fsck", "-fn", image], check=True, stdout=subprocess.DEVNULL)
    fresh = Ext4(image)
    for name, digest in {**PINS, **ORIGINAL, **PAIR}.items():
        member(fresh, "/system/" + name, digest)
    for name in changed:
        check(fresh.meta(name) == ref.meta(name), "owner, mode or context changed")
    check(fresh.read(PROP) == new_props, "channel tag")
    result = sha(image)
    print("system.img", result, flush=True)
    check(result == RESULT and image.stat().st_size == LENGTH, "unexpected image")
    report = dict(parent=PARENT, system=result, channel="12L-" + VERSION, abi=proof,
                  size_bytes=LENGTH, edits=fs.edits, unchanged=PINS)
    (folder / "image.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                                        encoding="utf8")
    return image
