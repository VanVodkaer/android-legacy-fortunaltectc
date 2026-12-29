#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Validate the Rev11 Android base overlay, optionally applying it to a Linux checkout."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "android"
sys.path.insert(0, str(ROOT / "tools/next"))
from replay12 import check, digest, projects, replay, safe  # noqa: E402


def verify_lfs(tree):
    data = json.loads((ROOT / "manifests/platform-deps.json").read_bytes())
    targets = {name: info for name, info in data.items() if name.startswith("external/")}
    check(len(targets) == 2, "WebView dependency list")
    for name, info in targets.items():
        path = safe(tree, name)
        check(path.is_file() and path.stat().st_size == info["size"] and
              digest(path) == info["sha256"], "wrong WebView file or unresolved Git LFS pointer " + name)
    print("PASS WebView LFS inputs")


def prepare(tree, blobs=None, apply=False, check_projects=False, check_lfs=False):
    index = json.loads((SOURCE / "source-index.json").read_bytes())
    manifest = SOURCE / "all-source-commits.xml"
    check(digest(manifest) == index["manifest_sha256"], "changed manifest")
    check(tree.is_dir() and tree != Path("/") and (tree / "build/make/core").is_dir(),
          "expected an Android checkout")
    check(tree != ROOT and ROOT not in tree.parents and tree not in ROOT.parents,
          "keep Android and this repository in separate directories")
    if check_projects:
        projects(SOURCE, tree)
    if check_lfs:
        verify_lfs(tree)
    check(not apply or blobs is not None, "--apply requires an external file tree (--blobs)")
    if blobs is None:
        blobs = tree
    check(blobs.is_dir(), "missing external directory")
    if apply:
        check(not (blobs == tree or tree in blobs.parents or blobs in tree.parents),
              "keep your input files outside the Android checkout")
    files = index["files"]
    external = index.pop("external")
    check(len(files) == 88 and len(external) == 90 and not files.keys() & external.keys(),
          "unexpected overlay layout")
    # Reuse replay12's checks for all original hashes, symlinks, file modes and
    # local edits. This temporary tree also works for an already applied checkout.
    with tempfile.TemporaryDirectory(prefix="ctc-overlay-") as tmp:
        stage = Path(tmp).resolve()
        shutil.copyfile(manifest, stage / manifest.name)
        for entries, source in ((files, SOURCE / "overlay"), (external, blobs)):
            for name, info in entries.items():
                src = safe(source, name)
                check(src.is_file() and src.stat().st_size == info["size"], "missing or wrong size " + name)
                check(digest(src) == info["after"], "SHA-256 mismatch " + name)
                dest = safe(stage / "overlay", name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
        index["files"] = {**files, **external}
        (stage / "payload.json").write_text(json.dumps(index), encoding="utf-8")
        replay(stage, tree, apply)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree", type=Path, help="Linux checkout, separate from this repo")
    cli.add_argument("--blobs", type=Path, help="Directory with paths from source-index.json -> external")
    cli.add_argument("--apply", action="store_true", help="Write the overlay after checking all inputs")
    cli.add_argument("--check-projects", action="store_true", help="Verify the 1077 checkout revisions")
    cli.add_argument("--check-lfs", action="store_true", help="Verify the two prebuilt WebView APKs")
    args = cli.parse_args()
    check(sys.platform == "linux" and sys.version_info >= (3, 11), "use Python 3.11+ on Linux")
    prepare(args.tree.resolve(strict=True), args.blobs.resolve(strict=True) if args.blobs else None,
            args.apply, args.check_projects, args.check_lfs)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR {exc}")
