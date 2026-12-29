#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compile standalone C/C++ fixtures in a disposable Linux directory."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "network": "tools/next/ctc_display12/net43_test.cpp",
    "identity": "tools/next/boot12_lab/identity_test.cpp",
    "policy": "tools/next/CtcPolicyTest.cpp",
    "controls": "tools/next/ctc_r11b/test_logic.c",
    "display": "recovery/display-tests.c",
    "panel": "android/tests/panel_math.c",
}


def run(name, src, folder, arm=False, cross=None):
    target = folder / (name + ("-arm" if arm else ""))
    cpp = src.suffix == ".cpp"
    cc = "g++" if cpp else "gcc"
    flags = ["-O2", "-Wall", "-Werror", "-std=c++17" if cpp else "-std=gnu11"]
    env = os.environ.copy()
    if arm:
        cc = "arm-linux-gnueabi-" + cc
        flags.extend(["-static", "-march=armv7-a", "-marm"])
        if cross:
            flags.append(f"--sysroot={cross}")
            env["PATH"] = f"{cross}/usr/bin:" + env["PATH"]
            lib = f"{cross}/usr/lib/x86_64-linux-gnu"
            env["LD_LIBRARY_PATH"] = os.pathsep.join(filter(None, (lib, env.get("LD_LIBRARY_PATH"))))
    subprocess.run([cc, *flags, src, "-o", target], cwd=folder, env=env, check=True)
    command = ["qemu-arm-static", target] if arm else [target]
    return subprocess.check_output(command, cwd=folder, env=env, timeout=45)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--arm", action="store_true", help="Also compare the C fixtures on ARMv7 user mode")
    cli.add_argument("--cross", type=Path, help="Optional local GNU EABI cross root for --arm")
    cli.add_argument("--image", type=Path, help="Check the brightness table in uncompressed kernel Image")
    args = cli.parse_args()
    cross = args.cross.resolve(strict=True) if args.cross else None
    if cross and not args.arm:
        cli.error("--cross requires --arm")
    with tempfile.TemporaryDirectory(prefix="ctc-host-") as tmp:
        folder = Path(tmp)
        (folder / "root/ctc").mkdir(parents=True)
        for name, filename in CASES.items():
            src = ROOT / filename
            output = run(name, src, folder)
            if args.arm and src.suffix == ".c":
                if run(name, src, folder, arm=True, cross=cross) != output:
                    raise ValueError(f"ARMv7 result differs for {name}")
            if name == "panel":
                if len(output) != 256 or bytes(sorted(output)) != output:
                    raise ValueError("non-monotonic display curve")
                if [output[i] for i in (0, 1, 83, 102, 224, 255)] != [0, 7, 68, 83, 220, 255]:
                    raise ValueError("wrong DCS levels")
                if args.image and args.image.read_bytes().count(output) != 1:
                    raise ValueError("brightness table missing from kernel Image")
                print("PASS HX8389C 256 brightness levels")
            else:
                print(name, output.decode().strip())
    print("PASS", len(CASES), "standalone tests")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR {exc}")
