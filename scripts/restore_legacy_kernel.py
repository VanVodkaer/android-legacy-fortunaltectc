#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Restore an early msm8916 kernel experiment, without compiling or using ADB."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_kernel import child, require, sha, tree_digest


def git_patch(dest, source, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_CEILING_DIRECTORIES=str(dest.parent))
    subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", *args, source],
                   env=env, cwd=dest, check=True)


def port18(dest, patches):
    # Replay only the source preparation from tools/build-kernel.sh, including
    # the original camera exclusion. Do not run make or install toolchains.
    for i, patch in enumerate(patches):
        flags = ["--exclude=drivers/media/platform/msm/camera_v2_j5/*"] if i == 0 else []
        git_patch(dest, patch, *flags)
    subprocess.run(["sed", "-i", "/{26714, 700},/d", "drivers/battery/fortuna_battery_data.h"],
                   cwd=dest, check=True)
    subprocess.run(["sed", "-i", "s/^CONFIG_RESTART_REASON_SEC_PARAM=y/"
                    "# CONFIG_RESTART_REASON_SEC_PARAM is not set/",
                    "arch/arm/configs/msm8916_sec_fortuna_ctc_defconfig"], cwd=dest, check=True)
    (dest / ".ctc-imported").touch(exist_ok=False)
    subprocess.run([sys.executable, "-IBu", ROOT / "tools/port_kernel.py"],
                   cwd=dest, env=dict(os.environ, WORK=str(ROOT)), check=True)


def restore(branch, inputs, dest):
    plan = json.loads((ROOT / "legacy/kernels/trees.json").read_bytes())[branch]
    upstream = json.loads((ROOT / "sources/upstream-archives.json").read_bytes())
    archives = {record["source"]: record for record in upstream}
    record = archives[plan["archive"]]
    archive = child(inputs, record["source"])
    require(archive.is_file() and archive.stat().st_size == record["bytes"] and
            sha(archive) == record["sha256"] == plan["archive_sha256"], "upstream archive mismatch")
    for name, expected in plan["inputs"].items():
        require(sha(child(ROOT, name)) == expected, "changed source " + name)
    dest.mkdir()
    subprocess.run(["tar", "--extract", "--gzip", "--file", archive, "--no-same-owner",
                    "--strip-components=1", "--directory", dest], check=True)
    patches = [child(ROOT, name) for name in plan["patches"]]
    if branch == "kernel14":
        git_patch(dest, patches[0])
        (dest / ".control-fixes").touch(exist_ok=False)
    elif branch == "kernel18":
        port18(dest, patches)
        # The saved experimental tree predates port_kernel.py's boot governor
        # change. Keep that historical state separate from the shared recipe.
        git_patch(dest, child(ROOT, plan["post_patch"]))
    count, digest = tree_digest(dest)
    require((count, digest) == (plan["source_files"], plan["tree_sha256"]),
            f"unexpected {branch} source tree ({count} files, {digest})")
    print("PASS", branch, count, digest, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("branch", choices=("kernel14", "kernel17", "kernel18"))
    parser.add_argument("inputs", type=Path, help="Directory of pinned upstream archives")
    parser.add_argument("output", nargs="?", type=Path, help="New folder, omit to verify only")
    args = parser.parse_args()
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    inputs = args.inputs.resolve(strict=True)
    require(inputs.is_dir(), "archive directory required")
    out = args.output.absolute() if args.output else None
    if out:
        require(out.resolve() == out and not out.exists() and not out.is_symlink()
                and out.parent.is_dir() and not out.is_relative_to(ROOT),
                "choose a new source directory outside the repository")
    os.umask(0o022)
    with tempfile.TemporaryDirectory(dir=out.parent if out else None, prefix="ctc-tree-") as tmp:
        tree = Path(tmp).resolve() / args.branch
        restore(args.branch, inputs, tree)
        if out:
            require(not out.exists() and not out.is_symlink(), "destination already exists")
            tree.rename(out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR {exc}")
