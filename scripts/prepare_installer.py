#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prepare C4.3 installer dependencies from source in a new Linux directory."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from verify import checked, load, local, require, sha  # noqa: E402

FB1 = "SM-G5309W-TWRP-FB1/Packages/SM-G5309W-Rev11-TWRP-3.7.0-FB1.tar.md5"
FB1_SHA = "2e3e8c9899b806ca0377f54905c5001f42b023ac62800b706369265fd592b566"
RECOVERY_SHA = "5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779"
ARCHIVES = {
    "mbedtls.tar.gz": "828ed5cde86688ff0c9de511cabd1598544006336759a75aa917cb2c58f1128f",
    "zlib.tar.gz": "b99a0b86c0ba9360ec7e78c4f1e43b1cbdf1e6936c8fa0f6835c0cd694a495a1",
}
SOURCES = {
    "build-updater.sh": "5c52fe7a4c96c8ca4e7b0596ee7fa03743da5a76ff5a2e55188518ce1095d6c9",
    "update.c": "7f0f9d7d2cef55df841123be79dd9cb718eb6ea6294f187b15ce65600da9e629",
}
PROBES = {
    "probe-release": "482e5356ea68aceb0e19068ec1d00b74b3c961354a34dc01c8bf32e39df70bfc",
    "probe-fixture": "6227d812d4dff16f4ba59fd26ad44b328f85434d818802d41b333658e4a155f6",
}


def read_fb1(inputs):
    """Return only the pinned recovery fixture. Never extract a member by path."""
    archive = local(inputs, FB1)
    spec = load("manifests/build-inputs.json")["inputs"][FB1]
    require(spec["sha256"] == FB1_SHA, "FB1 package reference")
    checked(archive, spec)
    with tarfile.open(archive, "r:") as tar:
        members = tar.getmembers()
        require(len(members) == 1, "FB1 package layout")
        item = members[0]
        require(item.name == "recovery.img" and item.isreg() and item.size == 12806160,
                "FB1 recovery layout")
        with tar.extractfile(item) as stream:
            image = stream.read()
    require(hashlib.sha256(image).hexdigest() == RECOVERY_SHA, "FB1 recovery SHA-256")
    return image


def prepare(inputs, workspace, out):
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    require(not out.exists() and not out.is_symlink() and out.resolve() == out and out.parent.is_dir(),
            "choose a new directory without symlinks")
    cross = workspace / "cross"
    require((cross / "usr/bin/arm-linux-gnueabi-gcc").is_file(), "missing ARM GNU EABI compiler")
    specs = load("manifests/build-inputs.json")["inputs"]
    archives = {}
    for name, digest in ARCHIVES.items():
        rel = "SM-G5309W-R11.4-Lite-HW1/Source/downloads/" + name
        require(specs[rel]["sha256"] == digest, name)
        archives[name] = local(inputs, rel)
        checked(archives[name], specs[rel])
    for name, digest in SOURCES.items():
        require(sha(ROOT / "tools" / name) == digest, name)
    read_fb1(inputs)
    out.mkdir(mode=0o700)
    (out / "cross").symlink_to(cross, target_is_directory=True)
    work = out / "source"
    downloads = work / "downloads"
    downloads.mkdir(parents=True)
    (work / "tools").mkdir()
    for name, source in archives.items():
        shutil.copyfile(source, downloads / name)
        require(sha(downloads / name) == ARCHIVES[name], name)
    for name, digest in SOURCES.items():
        shutil.copyfile(ROOT / "tools" / name, work / "tools" / name)
        require(sha(work / "tools" / name) == digest, name)
    env = dict(os.environ, TOP=str(out), WORK=str(work))
    subprocess.run(["/bin/bash", work / "tools/build-updater.sh"], env=env, cwd=out, check=True)
    for arch in ("host", "arm"):
        folder = out / "updater" / arch
        require(len(list(folder.glob("*.o"))) == 10, f"missing {arch} objects")
        for name, digest in PROBES.items():
            path = folder / name
            require(path.is_file() and os.access(path, os.X_OK), f"missing {arch} {name}")
            if arch == "arm":
                require(sha(path) == digest, f"ARM probe mismatch {name}")
    print("PASS installer dependencies, ARM probes and FB1 fixture")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        prepare(args.inputs.resolve(strict=True), args.workspace.resolve(strict=True),
                args.output.absolute())
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR {exc}")
