#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Restore the historical Rev11 ARM64 source tree. No image, boot test or device I/O."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools/next")]
from build_kernel import require, restore, sha  # noqa: E402
from native_snapshot import inventory  # noqa: E402

SOURCE = ROOT / "research/Native64-Rev11/Kernel"
RECORD = "5bb8be2ba02678451c738d9980f9b3d431fc64f8e932413d5694e13ea3901632"
CONFIG = "d7268b8d92462a92bfc501d4a469d141dd1d7acd105845d21d91dce86cfe9829"


def references():
    record = SOURCE / "source.json"
    require(sha(record) == RECORD, "historical source inventory")
    meta = json.loads(record.read_bytes())
    require(sha(SOURCE / "rev11-arm64.patch") == meta["patch"], "ARM64 patch")
    require(sha(SOURCE / "rev11.config") == CONFIG, "ARM64 config")
    return meta


def verify_tree(folder, meta, after):
    group = "result" if after else "base"
    entries, digest = inventory(folder)
    require(len(entries) == meta[group + "_files"] and digest == meta[group], group)
    for name, pair in meta["changed"].items():
        require(entries.get(name) == pair[int(after)], name)
    print("PASS", group, len(entries), digest, flush=True)


def recreate(archive, dest):
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    require(dest.parent.is_dir() and dest.resolve() == dest and not dest.exists()
            and not dest.is_symlink(), "choose a fresh Linux directory")
    require(not dest.is_relative_to(ROOT), "keep the kernel outside this repository")
    require(shutil.disk_usage(dest.parent).free >= 2 * 1024**3, "need 2 GiB scratch space")
    meta = references()
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix="ctc-arm64-") as tmp:
        tree = Path(tmp) / "tree"
        restore(archive, tree, "r11.2")
        # The archived source-only tar excluded this empty preparation marker.
        marker = tree / ".ctc-prepare"
        require(marker.is_file() and not marker.is_symlink() and marker.stat().st_size == 0,
                "unexpected preparation marker")
        marker.unlink()
        verify_tree(tree, meta, False)
        subprocess.run(["patch", "--quiet", "--forward", "--binary", "--batch", "--fuzz=0",
                        "-p1", "-d", tree, "-i", SOURCE / "rev11-arm64.patch"], check=True)
        verify_tree(tree, meta, True)
        require(not dest.exists() and not dest.is_symlink(), "output exists")
        tree.rename(dest)
    print("PASS historical ARM64 sources only. No device or boot image involved.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path, help="Same pinned upstream tar.gz as build_kernel.py")
    cli.add_argument("output", type=Path, help="New Linux source directory")
    args = cli.parse_args()
    try:
        recreate(args.archive.resolve(strict=True), args.output.absolute())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR {exc}")
