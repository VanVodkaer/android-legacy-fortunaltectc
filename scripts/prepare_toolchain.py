#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a local, pinned GCC 4.9 toolchain. Never modify a global toolchain."""

import argparse
import hashlib
import json
import tarfile
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys

# AOSP android-10.0.0_r47. Gitiles may regenerate gzip timestamps and headers.
# Bind paths, symlink targets, executable bits and SHA-256 of every file.
TREE = "8423df7beaf441e5caf54b2fef68def22b967211cb5faed9ad69d10d6725ecee"


def load_archive(archive):
    inventory, data, links = {}, {}, {}
    total = 0
    if archive.stat().st_size > 60 * 1024**2:
        raise ValueError("unexpected archive size")
    with tarfile.open(archive, mode="r|gz") as tar:
        for number, member in enumerate(tar):
            name = member.name
            rel = PurePosixPath(name)
            if (number >= 256 or not rel.parts or rel.is_absolute() or ".." in rel.parts
                    or rel.as_posix() != name or name in inventory):
                raise ValueError("unexpected archive entry")
            if member.isdir():
                continue
            if member.issym():
                inventory[name] = ["link", member.linkname]
                links[name] = member.linkname
                continue
            total += member.size
            if (not member.isreg() or member.size < 0 or member.size > 20 * 1024**2
                    or total > 150 * 1024**2):
                raise ValueError("unexpected archive layout")
            with tar.extractfile(member) as source:
                contents = source.read()
            data[name] = contents
            inventory[name] = [bool(member.mode & 0o111), hashlib.sha256(contents).hexdigest()]
    manifest = json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()
    if len(inventory) != 193 or hashlib.sha256(manifest).hexdigest() != TREE:
        raise ValueError("GCC 4.9 file manifest differs from AOSP android-10.0.0_r47")
    return inventory, data, links


def prepare(archive, output):
    if sys.platform != "linux" or os.getuid() == 0 or sys.version_info < (3, 11):
        raise ValueError("use Python 3.11+ as a regular Linux user")
    if output.exists() or output.is_symlink() or output.resolve() != output:
        raise ValueError("need a fresh directory without symlinks")
    inventory, files, links = load_archive(archive)
    # Do not extract arbitrary tar members. Create only the verified regular
    # files, then relative links from the pinned tree, inside a new directory.
    output.mkdir(mode=0o700)
    for name, data in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as dest:
            dest.write(data)
        path.chmod(0o755 if inventory[name][0] else 0o644)
    for name, target in links.items():
        path = output / name
        if Path(target).is_absolute() or not (path.parent / target).resolve().is_relative_to(output):
            raise ValueError(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target)
    tools = output / "bin"
    cross = output / "ctc"
    cross.mkdir()
    for exe in sorted(tools.glob("arm-linux-androidkernel-*")):
        target = tools / "arm-linux-androideabi-gcc-4.9.x" if exe.name.endswith("-gcc") else exe
        if not target.resolve().is_relative_to(output) or not os.access(target, os.X_OK):
            raise ValueError(f"missing executable {target.name}")
        (cross / exe.name).symlink_to(Path("..") / "bin" / target.name)
    for command in ("gcc", "as", "ld", "objcopy"):
        tool = cross / f"arm-linux-androidkernel-{command}"
        version = subprocess.check_output([tool, "--version"], text=True).splitlines()[0]
        print("PASS", version)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path, help="gcc4.9.tar.gz")
    cli.add_argument("output", type=Path, help="New Linux directory")
    args = cli.parse_args()
    try:
        prepare(args.archive.resolve(strict=True), args.output.absolute())
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR {exc}")
