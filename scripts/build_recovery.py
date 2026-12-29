#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild the FB1 kernel and recovery-only archive with the existing R11.2 ramdisk."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools/ctc11lite"
sys.path[:0] = [str(ROOT / "scripts"), str(TOOLS)]
from build_kernel import require, restore, sha, verify_payload  # noqa: E402
import pack_recovery_fb as fb  # noqa: E402

EXPECTED = "2e3e8c9899b806ca0377f54905c5001f42b023ac62800b706369265fd592b566"


def run(args):
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    archive = args.archive.resolve(strict=True)
    reference = args.recovery.resolve(strict=True)
    original = reference.read_bytes()
    require(hashlib.sha256(original).hexdigest() == fb.approved, "R11.2 recovery input")
    config = ROOT / "recovery/config"
    require(sha(config) == fb.cfgsha, "FB1 config")
    patch = ROOT / "recovery/rev11-mdss-fbdev.patch"
    require(sha(patch) == fb.patchsha, "display patch")
    out = args.output.absolute() if args.output else None
    require(not (args.check_only and out), "--check-only cannot export a package")
    if out:
        require(out.parent.is_dir() and not out.exists() and not out.is_symlink() and
                out == out.resolve(), "use a new directory")
    deps = args.workspace.resolve(strict=True)
    work = args.workdir.resolve(strict=True)
    require(shutil.disk_usage(work).free > 3 * 1024**3, "need 3 GiB scratch")
    with tempfile.TemporaryDirectory(dir=work, prefix="fb1-") as temp:
        top = Path(temp)
        for name in ("sysroot", "toolchain", "cross"):
            src = deps / name
            if name == "toolchain" and args.toolchain:
                src = args.toolchain.resolve(strict=True)
            require(src.is_dir(), src)
            (top / name).symlink_to(src, target_is_directory=True)
        restore(archive, top / "kernel28t", "twrp")
        (top / "k28tobj").mkdir()
        shutil.copyfile(config, top / "k28tobj/.config")
        build = top / "build/ctcfb"
        env = dict(os.environ, TOP=temp, FB_WORK=str(build),
                   PYTHONDONTWRITEBYTECODE="1", LC_ALL="C", JOBS=str(args.jobs))
        env["PATH"] = f"{top}/cross/usr/bin:" + env["PATH"]
        lib = f"{top}/cross/usr/lib/x86_64-linux-gnu"
        env["LD_LIBRARY_PATH"] = lib + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
        subprocess.run(["bash", TOOLS / "build_recovery_fb.sh"], cwd=top, env=env, check=True)
        subprocess.run([sys.executable, "-B", TOOLS / "check_recovery_fb.py"],
                       cwd=top, env=env, check=True)
        require(sha(build / patch.name) == fb.patchsha, "generated patch")
        require(sha(build / "display-tests.c") == sha(ROOT / "recovery/display-tests.c"),
                "generated display tests")
        if args.check_only:
            obj = build / "obj"
            verify_payload("fb1", obj / "arch/arm/boot/Image", obj / ".config", obj / "System.map")
            return
        require(sha(build / "zImage") == fb.ksha,
                "recovery kernel differs (see docs/build.md, --check-only)")
        _, data, info = fb.pack(original, (build / "zImage").read_bytes())
        require(hashlib.sha256(data).hexdigest() == info["archive"] == EXPECTED, fb.file)
        if out:
            out.mkdir()
            with (out / fb.file).open("xb") as handle:
                handle.write(data)
            require(sha(out / fb.file) == EXPECTED, "output check")
        print("PASS", fb.file, EXPECTED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Pinned stock kernel .tar.gz")
    parser.add_argument("recovery", type=Path, help="Local R11.2-recovery.bin")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "g5309w")
    parser.add_argument("--toolchain", type=Path, help="Optional alternative GCC 4.9 directory")
    parser.add_argument("--check-only", action="store_true", help="Compare the kernel without packing")
    parser.add_argument("--output", type=Path, help="Optional new directory for the verified FB1 tar.md5")
    parser.add_argument("--workdir", type=Path, default=Path("/dev/shm"))
    parser.add_argument("-j", "--jobs", type=int, default=4)
    try:
        options = parser.parse_args()
        require(options.jobs > 0, "expected positive job count")
        run(options)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR {exc}")
