#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify or reconstruct the local Ubuntu tool directories. Never install system packages."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import ROOT, local, require, sha  # noqa: E402

CATALOG = "c80111c73faf33add3ea9ae180ab7e1235144e00ea55bc921bf2a4346f916667"
TREES = {
    "cross": (2398, "627285a6499f4ab95a13bb96ff37ddb45ddb30e8139217cc16bcd6ebb7a8f8b8"),
    "sysroot": (514, "7848e1a060510c737fd0b35443b5dc7d0ae441c4d98c4e32a3744981d347a9c2"),
    "lab/sysroot": (2737, "c1d746d52eba24d81fca987f1a44e3d6aaf78b0f87bf205d7b04d207c7cbff9d"),
}
# The original kernel utilities were a subset of the ARMv7 host packages.
KERNEL_TOOLS = frozenset("""
    android-libbase android-liblog android-libsparse android-sdk-libsparse-utils bison
    brotli cpio device-tree-compiler flex libfdt-dev libfdt1 libfl2 libncurses-dev
    libssl-dev lz4 python3-brotli python3-libfdt zlib1g-dev
""".split())
HOST_TOOLS = {
    "bison": "cross/usr/bin/bison",
    "cpio": "cross/usr/bin/cpio",
    "flex": "cross/usr/bin/flex",
    "m4": "lab/sysroot/usr/bin/m4",
    "python": "/usr/bin/python3",
}


def catalog():
    path = ROOT / "manifests/host-archives.json"
    require(sha(path) == CATALOG, "host archive catalog changed")
    records = json.loads(path.read_bytes())
    require({key: len(values) for key, values in records.items()} == {"debs": 29, "lab/debs": 57},
            "host archive inventory")
    return records


def plan(folder):
    items = []
    problems = []
    for group, files in catalog().items():
        for name, expected in files.items():
            path = local(folder, f"{group}/{name}")
            if not path.is_file():
                path = local(folder, name)
            if not path.is_file() or sha(path) != expected:
                problems.append(f"{group}/{name}")
                continue
            roots = ["cross"] if group == "debs" else ["lab/sysroot"]
            if group == "debs" and name.split("_", 1)[0] in KERNEL_TOOLS:
                roots.append("sysroot")
            items.append((path, expected, roots))
    require(not problems, "missing or modified packages\n" + "\n".join(problems))
    return items


def fingerprint(root):
    require(root.is_dir() and root.resolve() == root, f"missing or redirected directory {root}")
    rows = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            link = os.readlink(path)
            require(not os.path.isabs(link) and path.resolve().is_relative_to(root),
                    f"external link in tool tree {rel}")
            rows[rel] = ["link", link]
        elif path.is_file():
            if path.parent.name == "__pycache__" and path.suffix == ".pyc":
                continue
            rows[rel] = [bool(path.stat().st_mode & 0o111), sha(path)]
        else:
            require(path.is_dir(), f"unexpected entry {rel}")
    table = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    return len(rows), hashlib.sha256(table).hexdigest()


def verify(workspace):
    for name, expected in TREES.items():
        result = fingerprint(workspace / name)
        require(result == expected, f"{name} differs from host reference {result}")
        print("PASS", name, result[0], "entries")
    for name, target in HOST_TOOLS.items():
        link = workspace / "lab/host/bin" / name
        require(link.is_symlink() and link.samefile(workspace / target) and os.access(link, os.X_OK),
                f"missing or wrong Soong tool {name}")
    print("PASS Soong tool links")


def prepare(folder, workspace):
    require(workspace.parent.is_dir() and not workspace.exists() and not workspace.is_symlink()
            and workspace.resolve() == workspace, "choose a fresh workspace with an existing parent")
    require(not workspace.is_relative_to(ROOT), "keep host tools outside this repository")
    require(shutil.which("dpkg-deb"), "dpkg-deb is required")
    items = plan(folder)
    with tempfile.TemporaryDirectory(dir=workspace.parent, prefix="ctc-host-") as tmp:
        stage = Path(tmp) / "workspace"
        for name in TREES:
            (stage / name).mkdir(parents=True)
        for path, expected, targets in items:
            # Supply the exact bytes just checked. dpkg-deb extracts data only.
            data = path.read_bytes()
            require(hashlib.sha256(data).hexdigest() == expected, f"archive changed {path.name}")
            for root in targets:
                subprocess.run(["dpkg-deb", "--extract", "-", stage / root], input=data, check=True)
        host = stage / "lab/host/bin"
        host.mkdir(parents=True)
        for name, target in HOST_TOOLS.items():
            ref = target if os.path.isabs(target) else os.path.relpath(stage / target, host)
            (host / name).symlink_to(ref)
        verify(stage)
        require(not workspace.exists() and not workspace.is_symlink(), "workspace exists")
        stage.rename(workspace)
    print("PASS local tools prepared", workspace)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path, help="Linux workspace outside the Git checkout")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Check existing tool directories read-only")
    mode.add_argument("--archives", type=Path, help="Local .deb files, flat or in debs/ and lab/debs/")
    args = parser.parse_args()
    try:
        require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
        if args.check:
            verify(args.workspace.resolve(strict=True))
        else:
            prepare(args.archives.resolve(strict=True), args.workspace.absolute())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR {exc}")
