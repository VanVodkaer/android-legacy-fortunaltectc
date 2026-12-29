#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify an extracted SM-G5309W C4.4-HD1 directory offline with Python 3.11+."""
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

PINNED = {
    "Verification/image-hd1.json": "b14b3537950a3b6ad89a93b469881137bf854a9a7718f705ad091139886c765d",
    "Verification/install-hd1.json": "3fa3fe0d4fb057368acefbae9386a20cd6986027fef11916f6f5e7ff770c5787",
    "Verification/phone-hd1.json": "9d020334e23440862d97a19807b4b27f7fbf84d4b031d9347442aa43f15064c6",
    "Verification/release-hd1.json": "1cd3f8fd617ca54b4f4eee4209469a6829dfd331a24d51dcc87f483bea7cb6fd",
    "Diagnostics/hd-recorder.apk": "815a230825ea5884b1a74b4c114aa9899e59b271039d036bcc569e0c939ffa91",
    "Diagnostics/hd-surface.apk": "96403464bb532fe407e0f5dca43722f53b1e92a3a1c69fac9e1641d730722192",
}
SYSTEM = "028b2efb46a06036258f23462aefc37e730cf8254f9d33005467504cfa5212fa"


def check(condition, detail):
    if not condition:
        raise ValueError(str(detail))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(root):
    check(sys.version_info >= (3, 11), "Python 3.11+ required")
    index = root / "SHA256SUMS.txt"
    check(index.resolve() == index and index.is_file(), "checksum list")
    records = {}
    for row in index.read_text(encoding="utf8").splitlines():
        digest, name = row.split("  ", 1)
        check(re.fullmatch(r"[0-9a-f]{64}", digest) and name not in records, "invalid checksum list")
        records[name] = digest
    files = {}
    for path in root.rglob("*"):
        check(path.resolve() == path and not path.is_symlink(), "link in distribution")
        if path.is_file() and path != index:
            files[path.relative_to(root).as_posix()] = path
    check(set(records) == set(files), "missing or unexpected files")
    for name, expected in PINNED.items():
        check(records.get(name) == expected, name)
    for name, file in files.items():
        check(sha(file) == records[name], name)

    def read(key):
        return json.loads(files["Verification/" + key + "-hd1.json"].read_bytes())

    releases = read("release")
    phone = read("phone")
    installed = read("install")
    check(set(releases) == {"full", "Magisk311", "NoRoot"}, "package list")
    check(read("image")["system"] == SYSTEM == phone["candidate_system"], "image identity")
    check(not phone["full_image_installed"] and installed["full_image_installed"],
          "temporary trial and full installation")
    check(installed["package_sha256"] == releases["full"]["sha256"] == phone["candidate_zip"] and
          installed["system_sha256"] == SYSTEM == installed["running_system_sha256"] and
          installed["write_bytes"] == releases["full"]["entries"]["system.img"]["size"],
          "installed ZIP and readback")
    check(installed["installer"]["exit"] == 0 and installed["boot_preserved"] and
          installed["recovery_unchanged"] and not installed["post_install_recording_test"],
          "installation scope")
    expected = set(PINNED) | {"verify.py", "请先阅读.md"}
    for tag, item in releases.items():
        name = ("Packages/" if tag == "full" else "BootOptions/") + item["zip"]
        expected.add(name)
        check(records[name] == item["sha256"] and item["system"] == SYSTEM, name)
        check(files[name].stat().st_size == item["bytes"], name)
        with zipfile.ZipFile(files[name]) as archive:
            entries = item["entries"]
            check(len(archive.namelist()) == len(entries) and
                  set(archive.namelist()) == set(entries), "members")
            for member in archive.infolist():
                row = entries[member.filename]
                check(member.file_size == row["size"], member.filename)
                with archive.open(member) as src:
                    check(hashlib.file_digest(src, "sha256").hexdigest() == row["sha256"],
                          member.filename)
        print("PASS", name)
    check(expected == set(files), "distribution inventory")
    print("PASS HD1", len(files), "files. Full installation and readback recorded.")
    print("Recording samples came from the earlier temporary library trial.")


if __name__ == "__main__":
    try:
        check(len(sys.argv) in (1, 2), "usage: verify.py [release-directory]")
        verify(Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) == 2 else Path(__file__).resolve().parent)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        sys.exit(f"ERROR {error}")
