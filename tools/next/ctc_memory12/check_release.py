#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline verification of an unpacked C4.4 distribution. No network, ADB, or writes."""
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

PINS = {
    "full": "7aa82e8fc3f2b425b3f28f10871e9841a2bed2842fea4b34405860a64ff45d5c",
    "Magisk311": "de432293bf42ed78c1c026493d8315ddf218dcb09bc6b0044788d5c3c28c43d7",
    "NoRoot": "b66d3fc2c58a8de1bc91dbc8843ee4678378d63d3e134d2d9d235c2ce1b6898c",
}
SYSTEM = "255f6e511806fafe634fec4faba05ae4da74288b4af723fa9ff5ed239da6c18b"


def need(value, what):
    if not value:
        raise ValueError(what)


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def check(root):
    need(sys.version_info >= (3, 11), "Python 3.11+ required")
    sums = {}
    for line in (root / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        value, name = line.split("  ", 1)
        need(re.fullmatch(r"[a-f0-9]{64}", value) and name and name not in sums, "index")
        sums[name] = value
    files = {}
    for path in root.rglob("*"):
        need(path.resolve() == path, "symbolic link")
        if path.is_file() and path != root / "SHA256SUMS.txt":
            files[path.relative_to(root).as_posix()] = path
    need(set(sums) == set(files), "unexpected or missing distribution files")
    for name, path in files.items():
        need(digest(path) == sums[name], name)
    spec = json.loads((root / "Verification/release-c4.4.json").read_bytes())
    device = json.loads((root / "Verification/device-c4.4.json").read_bytes())
    hw = json.loads((root / "Verification/hwui-c4.4.json").read_bytes())
    need(set(spec) == set(PINS) and device["package_sha256"] == PINS["full"], "wrong release")
    need(SYSTEM == device["system_sha256"] == hw["system"] and device["partition_readback"]
         and spec["full"]["entries"]["system.img"]["sha256"] == SYSTEM, "wrong system")
    for mode, expected in PINS.items():
        row = spec[mode]
        name = ("Packages/" if mode == "full" else "BootOptions/") + row["zip"]
        need(sums[name] == expected == row["sha256"] and row["system"] == SYSTEM, name)
        need(row["bytes"] == files[name].stat().st_size, name)
        with zipfile.ZipFile(files[name]) as z:
            members = row["entries"]
            need(len(z.namelist()) == len(members) and set(z.namelist()) == set(members), name)
            for item in z.infolist():
                info = members[item.filename]
                with z.open(item) as src:
                    need(item.file_size == info["size"] and
                         hashlib.file_digest(src, "sha256").hexdigest() == info["sha256"],
                         item.filename)
        print("PASS", name)
    print("PASS C4.4", len(files), "files")


if __name__ == "__main__":
    try:
        need(len(sys.argv) in (1, 2), "usage: verify.py [release-directory]")
        check(Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) == 2 else Path(__file__).resolve().parent)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        sys.exit(f"ERROR {exc}")
