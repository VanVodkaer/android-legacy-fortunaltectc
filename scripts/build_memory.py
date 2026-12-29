#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline C4.4 rebuild. Only authenticated C4.3 ZIPs are accepted as base images."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MEM = ROOT / "tools/next/ctc_memory12"
TRIAL = ROOT / "tools/next/ctc_trial12"
sys.path[:0] = [str(TRIAL), str(MEM), str(ROOT / "scripts")]
from reproduce import Build, DISPLAY, HW1, PYTHON, export, output_directory
from verify import checked, load, local, release, require, sha, verify_zip
import driver44


def read_base(rom, plain, work):
    refs = release()
    normal = work / "normal"
    normal.mkdir()
    for tag, path, members in (
            ("full", rom, {"system.img": work / "parent.img", "boot.img": normal / "manager.img"}),
            ("NoRoot", plain, {"boot.img": normal / "plain.img"})):
        spec = refs[tag]
        require(path.is_file() and not path.is_symlink(), "expected local ZIP")
        verify_zip(path, {tag: spec})
        with zipfile.ZipFile(path) as archive:
            for name, dst in members.items():
                with archive.open(name) as src, dst.open("xb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
                checked(dst, spec["entries"][name])
    with (work / "parent.json").open("x") as f:
        json.dump(dict(refs["full"], boot=refs["full"]["entries"]["boot.img"]["sha256"]), f)


def build_graphics(build, jobs):
    build.call(*PYTHON, ROOT / "scripts/prepare_android.py", build.tree, "--check-lfs")
    cache = build.d / "graphics"
    binary = cache / "out/target/product/fortunaltectc/system/lib/libhwui.so"
    for variant, digest in (("base", driver44.ORIGINAL), ("rev11", driver44.COMPILED)):
        print("Compiling Android ARM32 HWUI", variant, flush=True)
        build.call("/bin/bash", MEM / "build_hwui12.sh", CTC_HWUI_VARIANT=variant,
                   CTC_HWUI_WORK=cache, JOBS=jobs)
        require(sha(binary) == digest, "unexpected libhwui.so " + variant)
    return binary


def deltas(build):
    # These raw-device helpers remain in the ephemeral test directory only.
    d = build.d
    old, new = d / "parent.img", d / "current/system.img"
    rows = []
    for name, parent, target, report in [
            ("forward", old, new, d / "release/report.json"),
            ("reverse", new, old, d / "parent.json")]:
        out = d / name
        build.call(*PYTHON, DISPLAY / "extent.py", parent, target, d / "normal/manager.img",
                   report, out, TOP=d / "installer")
        row = json.loads((out / "report.json").read_bytes())
        require(len(row["files"]) == 10 and row["original"] == sha(parent)
                and row["target"] == sha(target), "unexpected installer test report")
        rows.append(row)
    a, b = rows
    require(a["before"] == b["payload"] and a["payload"] == b["before"] and
            a["ranges"] == b["ranges"] and a["files"] == b["files"], "delta mismatch")
    print("PASS ten forward and ten reverse installer cases,", a["bytes"], "bytes", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="local HW1 and FB1 directories")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "g5309w")
    parser.add_argument("--rom", type=Path, required=True, help="verified C4.3 Magisk full ZIP")
    parser.add_argument("--noroot", type=Path, required=True, help="verified C4.3 NoRoot boot ZIP")
    parser.add_argument("--compiled", type=Path, help="reuse an exact, verified C4.4 compiler output")
    parser.add_argument("--output", type=Path, help="new destination for the three verified ZIPs")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    require(1 <= args.jobs <= 16, "jobs outside 1..16")
    inputs = args.inputs.resolve(strict=True)
    workspace = args.workspace.resolve(strict=True)
    dest = output_directory(args.output) if args.output else None
    minimum = 14 if args.compiled else 50
    require(shutil.disk_usage(workspace).free >= minimum * 1024**3, "insufficient scratch space")
    name = f"{HW1}/Packages/SM-G5309W-R11-01-CHECK-ONLY.zip"
    checked(local(inputs, name), load("manifests/build-inputs.json")["inputs"][name])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="ctc-c44-", dir=workspace) as tmp:
        work = Path(tmp)
        build = Build(inputs, workspace, None, work)
        read_base(args.rom, args.noroot, work)
        build.call(*PYTHON, ROOT / "scripts/prepare_installer.py", inputs, workspace,
                   work / "installer")
        binary = args.compiled.absolute() if args.compiled else build_graphics(build, args.jobs)
        driver44.make(work / "parent.img", binary, work / "current")
        verified = build.packages(work / "current/system.img", version="C4.4")
        deltas(build)
        if dest:
            export(verified, dest)
    print("C4.4 verified. Temporary files removed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(f"ERROR {exc}")
