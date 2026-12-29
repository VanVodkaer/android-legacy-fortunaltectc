#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Test the actual HD1 header code against the native-handle test ABI."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

TESTS = Path(__file__).resolve().parent
ROM = TESTS.parent


def check(ok, why):
    if not ok:
        raise ValueError(why)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cxx", default="g++")
    cli.add_argument("--qemu-arm", help="Run a cross-compiled static ARM32 test")
    cli.add_argument("--sanitize", action="store_true", help="ASan, UBSan and leak checking on Linux")
    cli.add_argument("--tree", type=Path, help="Also check the three source pins and patch anchors")
    args = cli.parse_args()
    if args.sanitize and args.qemu_arm:
        cli.error("use native sanitizer checks separately from ARM32")
    bridge = runpy.run_path(str(ROM / "build.py"))
    patcher = runpy.run_path(str(ROM / "apply.py"))
    rules = [line.split("=", 1) for line in (ROM / "recorder.properties").read_text(encoding="ascii").splitlines()
             if line and not line.startswith("#")]
    asset = dict(rules)
    check(len(asset) == len(rules) == 8, "invalid recorder asset")
    check({asset[f"file.{i}"]: asset[f"digest.{i}"] for i in range(2)}
          == {"/" + name: digest for name, digest in bridge["PAIR"].items()}, "stale probe gate")
    check(set(bridge["PAIR"]).issubset(bridge["ORIGINAL"]), "unpaired inputs")
    check({asset[f"param.{i}"]: asset[f"value.{i}"] for i in range(2)}
          == {"ctc-recording-bridge": "hd1", "ctc-wrapper-generation": "hd1"}, "live pair checks")
    direct = (ROM.parent / "probe/recorder/Run.java").read_text(encoding="utf8")
    check('getAssets().open("recorder.properties")' in direct and direct.count("guard.checkLive(") == 2
          and direct.index("guard.checkFiles(") < direct.index("record(preview, fd)"), "unguarded recorder")
    if args.tree:
        files = patcher["changes"](args.tree.resolve(strict=True))
        check(len(files) == 6, "expected exactly three patched sources and three headers")
        print("PASS pinned source context and overlay")
    with tempfile.TemporaryDirectory() as temp:
        exe = Path(temp) / "frames"
        cmd = [args.cxx, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
               "-Wno-array-bounds", "-D_GLIBCXX_ASSERTIONS"]
        if args.sanitize:
            cmd += ["-fsanitize=address,undefined", "-g", "-fno-omit-frame-pointer", "-no-pie"]
        if args.qemu_arm:
            cmd += ["-static", "-march=armv7-a", "-mfpu=neon", "-pthread"]
        subprocess.run(cmd + [str(TESTS / "frames.cpp"), "-o", str(exe)], check=True)
        run = [args.qemu_arm, "-cpu", "cortex-a7", str(exe)] if args.qemu_arm else [str(exe)]
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1", UBSAN_OPTIONS="halt_on_error=1")
        result = subprocess.check_output(run, text=True, env=env, timeout=120)
        print(result.strip())
        check("PASS " in result and "fd_delta=0 handles=0" in result, "native test result")
        if args.qemu_arm:
            check("ptr=4 metadata=8" in result, "not an ARM32 metadata ABI")


if __name__ == "__main__":
    main()
