#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Recompile the selected C4.3 or C4.4 installers and exercise the 78 cases on disposable files."""

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/next/ctc_trial12"))
from reproduce import Build, HW1, PYTHON
from verify import checked, load, local, release, require, verify_zip


def unpack(path, spec, output):
    # Verify the exact release first. Read only the required file payloads.
    verify_zip(path, {"reference": spec})
    with zipfile.ZipFile(path) as archive:
        for name, dest in output.items():
            with archive.open(name) as source, dest.open("xb") as handle:
                shutil.copyfileobj(source, handle, length=1024**2)
            checked(dest, spec["entries"][name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="FB1 and HW1 input folders")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "g5309w")
    parser.add_argument("--version", choices=["C4.3", "C4.4"], default="C4.3")
    parser.add_argument("--rom", type=Path, required=True, help="Pinned Magisk full ZIP")
    parser.add_argument("--noroot", type=Path, required=True, help="Matching NoRoot BootOnly ZIP")
    parser.add_argument("--workdir", type=Path, help="Existing Linux scratch directory")
    args = parser.parse_args()
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    workspace = args.workspace.resolve(strict=True)
    inputs = args.inputs.resolve(strict=True)
    scratch = (args.workdir or workspace).resolve(strict=True)
    require(scratch.is_dir() and shutil.disk_usage(scratch).free >= 8 * 1024**3,
            "need 8 GiB of Linux scratch space")
    name = f"{HW1}/Packages/SM-G5309W-R11-01-CHECK-ONLY.zip"
    checked(local(inputs, name), load("manifests/build-inputs.json")["inputs"][name])
    specs = release(args.version)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="ctc-installer-", dir=scratch) as tmp:
        d = Path(tmp)
        build = Build(inputs, workspace, None, d)
        build.call(*PYTHON, ROOT / "scripts/prepare_installer.py", inputs, workspace, d / "installer")
        normal = d / "normal"
        normal.mkdir()
        unpack(args.rom, specs["full"], {"system.img": d / "system.img",
                                         "boot.img": normal / "manager.img"})
        unpack(args.noroot, specs["NoRoot"], {"boot.img": normal / "plain.img"})
        build.packages(d / "system.img", version=args.version)
    print("PASS three matching archives. Temporary files removed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(f"ERROR {exc}")
