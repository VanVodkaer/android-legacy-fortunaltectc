#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rebuild and verify the three C4.3 ZIPs offline. No phone connection needed."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
ROOT = TOOLS.parent
DISPLAY = HERE.parent / "ctc_display12"
HW1 = "SM-G5309W-R11.4-Lite-HW1"
PYTHON = ("/usr/bin/python3", "-IBu")
SYS_BIN = Path("out/target/product/fortunaltectc/system/bin")
sys.path[:0] = [str(ROOT / "scripts"), str(TOOLS), str(HERE.parent / "ctc_audio12")]
import labdelta
from raw_ext4 import Ext4
from verify import SYSTEM, checked, load, local, release, require, sha, verify_zip


def status(message):
    print(message, flush=True)


def environment(inputs, workspace):
    lab = workspace / "lab"
    android = lab / "los19"
    cross = workspace / "cross"
    prefixes = (cross, lab / "sysroot", workspace / "sysroot")
    paths = dict(
        HOME=Path.home(), W=workspace, TOP=workspace, WP=inputs, CTC_INPUT_ROOT=inputs,
        LAB=lab, TD=HERE.parent, TOP12=android, A32=lab / "ctc12r2", B32=lab / "armv7-r3",
        L12=lab / "armv7-handoff", CROSSDIR=cross, QROOT=lab / "sysroot", AUX=workspace / "sysroot",
        SDK=android / "prebuilts/sdk/tools/linux/bin",
        SIGN=android / "build/make/target/product/security",
        JAVA_HOME=android / "prebuilts/jdk/jdk11/linux-x86",
    )
    env = {k: str(v) for k, v in paths.items()}
    env.update(LANG="C.UTF-8", LC_ALL="C.UTF-8", PYTHONDONTWRITEBYTECODE="1")
    env["PATH"] = ":".join(str(p / "usr/bin") for p in prefixes) + ":/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    env["LD_LIBRARY_PATH"] = ":".join(str(p / "usr/lib/x86_64-linux-gnu") for p in prefixes)
    for directory in (cross / "usr/share/bison", Path("/usr/share/bison")):
        if directory.is_dir():
            env["BISON_PKGDATADIR"] = str(directory)
            break
    return env


def restore_r3(inputs, dest):
    """Apply the original board delta while streaming just the R2 system member."""
    r2 = inputs / labdelta.R2.relative_to(labdelta.HOME.parent)
    r3 = inputs / labdelta.R3.relative_to(labdelta.HOME.parent)
    require(sha(r2) == labdelta.R2_ARCHIVE and sha(r3) == labdelta.P3, "R2/R3 inputs")
    changes = labdelta.blocks(gzip.decompress(r3.read_bytes()))
    require(changes, "empty R3 delta")
    base = hashlib.sha256()
    with tarfile.open(r2, "r|gz", bufsize=labdelta.STEP) as tar:
        entry = next((m for m in tar if m.name == "demo/system.ext4"), None)
        require(entry and entry.isreg() and entry.size == labdelta.SIZE, "R2 system member")
        with tar.extractfile(entry) as stream, dest.open("xb") as out:
            for i in range(labdelta.SIZE // labdelta.STEP):
                chunk = stream.read(labdelta.STEP)
                require(len(chunk) == labdelta.STEP, "short read in R2")
                base.update(chunk)
                out.write(labdelta.patch(chunk, changes.get(i)))
    require(base.hexdigest() == labdelta.R2_HASH and sha(dest) == labdelta.R3_HASH, "R3 replay")
    status(f"PASS R3 {labdelta.R3_HASH}")


class Build:
    def __init__(self, inputs, workspace, stock, scratch):
        self.inputs = inputs
        self.workspace = workspace
        self.stock = stock
        self.d = scratch
        self.lab = workspace / "lab"
        self.tree = self.lab / "los19"
        self.camera = scratch / "camera"
        self.env = environment(inputs, workspace)

    def call(self, *args, **extra):
        env = {**self.env, **{k: str(v) for k, v in extra.items()}}
        # Soong output can be large. Keep only a tail for the console.
        with tempfile.TemporaryFile(dir=self.d) as log:
            result = subprocess.run(args, cwd=self.d, env=env, stdout=log, stderr=subprocess.STDOUT)
            length = log.tell()
            log.seek(max(0, length - (4096 if result.returncode else 220)))
            tail = log.read().decode("utf-8", errors="replace").strip()
        if result.returncode:
            raise ValueError(f"{args[0]} failed ({result.returncode}) {tail}")
        if tail:
            status(tail)

    def preflight(self):
        status("Checking external inputs, Android overlay and installer toolchain")
        specs = load("manifests/build-inputs.json")
        for key, folder in (("inputs", self.inputs), ("workspace", self.workspace)):
            for name, spec in specs[key].items():
                checked(local(folder, name), spec)
        checked(self.stock, specs["stock_kernel"])
        for name in ("gcc", "as", "ld", "objcopy"):
            tool = self.workspace / "toolchain/ctc" / f"arm-linux-androidkernel-{name}"
            require(tool.is_file() and os.access(tool, os.X_OK), f"missing {tool}")
        self.call(*PYTHON, ROOT / "scripts/prepare_android.py", self.tree, "--check-lfs")
        self.call(*PYTHON, ROOT / "scripts/prepare_installer.py", self.inputs,
                  self.workspace, self.d / "installer")

    def base_and_boot(self):
        d = self.d
        status("1/5  R3 base and resource overlay")
        restore_r3(self.inputs, d / "prod-r3.ext4")
        self.call("/bin/bash", HERE / "build_timeout.sh", d / "overlay")
        status("2/5  ARMv7 ACL kernel")
        self.call(*PYTHON, ROOT / "scripts/build_kernel.py", "build", self.stock, d / "kernel",
                  "--toolchain", self.workspace / "toolchain")
        status("3/5  Normal system and USB transport")
        self.call(*PYTHON, HERE / "product.py", d / "prod-r3.ext4",
                  self.lab / "armv7-handoff/check-firmware01/audio.primary.msm8916.so",
                  d / "overlay/CtcTimeout.apk", self.lab / "ctc12-tools/aapt2-8.7", d / "daily",
                  "--ram", "--rev11-mdp", "--rev11-io")
        patch = DISPLAY / "legacy-review.patch"
        require(sha(patch) == "e7d8f14e18bbf312777686394c20351575e92fe9edc7a69a83723ef91459b87a",
                "USB compatibility source")
        usb = d / "usbsource"
        self.call("/bin/bash", DISPLAY / "build_usb12.sh", CTC_USB_WORK=usb, CTC_FFS_PATCH=patch,
                  CTC_SYNC_KERNEL="3.10")
        adbd = usb / SYS_BIN.parent / "apex/com.android.adbd/bin/adbd"
        require(sha(adbd) == "5381dbc5891954b8d818cbaa38e086463740b836c373f1fcfde0c9e3ff74cf60",
                "same Rev11 USB binary")
        self.call(*PYTHON, DISPLAY / "usb35.py", d / "daily/system.img", adbd, d / "usb")
        system = d / "usb/system.img"
        self.call(*PYTHON, HERE / "normal_boot.py", self.lab / "armv7-r3/image03/lab-only.boot.bin",
                  d / "kernel/zImage", system, self.inputs / HW1 / "Apps/Magisk-v31.1.apk", d / "normal")
        return system

    def driver(self, number, system, *args, expected=None):
        dest = self.d / f"driver{number}"
        self.call(*PYTHON, DISPLAY / f"driver{number}.py", system, *args, dest)
        image = dest / "system.img"
        if expected:
            require(sha(image) == expected, f"driver{number} system mismatch")
        return image

    def framework(self, system):
        status("3b  WCNSS, Bluetooth, clock and System UI")
        for number in (36, 37, 38):
            system = self.driver(number, system)
        before = self.d / "before.apk"
        before.write_bytes(Ext4(system).read("/system/system_ext/priv-app/SystemUI/SystemUI.apk"))
        self.call(*PYTHON, DISPLAY / "quick_header.py", before, self.d / "header")
        status("3c  HAL1 and framework boot image")
        self.camera.mkdir()
        self.env.update(CTC_CAM_WORK=str(self.camera), JOBS="4")
        self.call(*PYTHON, DISPLAY / "prep_hal12.py")
        self.call("/bin/bash", DISPLAY / "build_cam12.sh")
        system = self.driver(39, system, self.camera / "out", self.d / "header/SystemUI.apk",
                             expected="84415bd75c2a2007634019f891e3fff0eae2f722000b38cb14fbbf7a6c88238c")
        return self.driver(40, system,
                           expected="ef535dfb917d7005d53d42ed9d1a11d1fe72dc2557c08c2bba93ef3eb55c918c")

    def component(self, script, variable, source, filename, original, modified):
        """Build each daemon twice, keeping the previous Soong output for incremental work."""
        binary = self.camera / SYS_BIN / filename
        for variant, checksum in (("base", original), ("rev11", modified)):
            settings = {f"CTC_{variable}_VARIANT": variant}
            if source:
                tree = self.tree if variant == "base" else self.camera / "port1"
                settings[f"CTC_{variable}_SOURCE"] = tree / source
            self.call("/bin/bash", DISPLAY / script, **settings)
            require(sha(binary) == checksum, f"{variant} {filename} mismatch")
        return binary

    def services(self, system):
        status("3d  Storage quota and init socket compatibility")
        vold = self.component(
            "build_disk12.sh", "DISK", "system/vold/Utils.cpp", "vold",
            "88a7256b5d2def09f3a72c91dcaaf28356055f8a0f15ffebff3e121dd696319e",
            "b53533323df10483e0d0d58ef498c3b4f70a31dac7bcedba4b0848819c225eca",
        )
        system = self.driver(41, system, vold,
                             expected="5790377196d63106765e3750e2aec1bdb34a91d5d2d810b93a246d6a3d0ed849")
        init = self.component(
            "build_sockets12.sh", "SOCKET", "system/core/init/service_utils.cpp", "init",
            "88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc",
            "048c947f7a3aa4efbb21f85a85a922db5259641ac38b87f18e5c2f3401da2427",
        )
        system = self.driver(42, system, init,
                             expected="fddfe5608774079806f68cf36578cf8ac1258f0d03fb08343b03d03d5c457468")
        status("3e  Wi-Fi routes, launcher resources and public trust anchors")
        self.env["CTC_NET_WORK"] = str(self.camera)
        netd = self.component(
            "build_net12.sh", "NET", None, "netd",
            "5aba29dca5a3730274bc9bc6aa112a0fce067677158674ad69249241e6596b55",
            "90a2b623a081bb7131eddd5e55eef2ee0accbce4dae76d79de436acc4abaafe7",
        )
        launcher = self.d / "trebuchet43"
        self.call("/bin/bash", DISPLAY / "hide_ime43.sh", launcher)
        for name in ("AndroidManifest.xml", "res/values/config.xml"):
            require(sha(launcher / name) == sha(ROOT / "android/launcher" / name), name)
        self.call("/usr/bin/g++", "-Wall", "-Wextra", "-Werror", "-std=c++17",
                  DISPLAY / "net43_test.cpp", "-o", self.d / "net43_test")
        self.call(self.d / "net43_test")
        return self.driver(43, system, netd, launcher / "TrebuchetOverlay.apk", DISPLAY / "roots43",
                           expected=SYSTEM)

    def packages(self, system, version="C4.3"):
        status("4/5  Full ZIP, both boot choices and installer fixtures")
        # Make legacy installer helpers use only freshly built libraries and probes.
        installer = self.d / "installer"
        self.call(*PYTHON, HERE / "package.py", system, self.d / "normal/manager.img",
                  self.inputs / HW1, self.d / "release", TOP=installer)
        self.call(*PYTHON, HERE / "options.py", system, self.d / "normal", self.d / "options",
                  TOP=installer)
        status("5/5  Checking three pre-recorded ZIPs and every archive member")
        packages = release(version)
        verified = []
        for key in ("full", "NoRoot", "Magisk311"):
            directory = self.d / "release" if key == "full" else self.d / "options" / key
            report = json.loads((directory / "report.json").read_bytes())
            spec = packages[key]
            for field in ("zip", "sha256", "tests", "system", "changes", "bytes"):
                require(report[field] == spec[field], f"{key} {field}")
            path = local(directory, spec["zip"])
            verify_zip(path, {key: spec})
            verified.append((path, spec["sha256"]))
            status(f"PASS {key}, {spec['tests']} installer tests")
        return verified


def output_directory(output):
    out = output.absolute()
    require(out.resolve() == out and not out.exists() and not out.is_symlink(),
            "new output directory required")
    require(out.parent.is_dir(), "create the output parent first")
    return out


def export(verified, out):
    out.mkdir()
    lines = []
    for file, expected in verified:
        dest = out / file.name
        with file.open("rb") as source, dest.open("xb") as target:
            shutil.copyfileobj(source, target, length=1024**2)
        require(sha(dest) == expected, dest.name)
        lines.append(f"{expected}  {file.name}\n")
    with (out / "SHA256SUMS.txt").open("x", encoding="ascii") as sums:
        sums.writelines(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="Local inputs (see docs/build.md)")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "g5309w", help="Linux workspace")
    parser.add_argument("--stock-kernel", type=Path, required=True, help="Pinned .tar.gz kernel source")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--output", type=Path, help="New directory for the three verified ZIPs")
    action.add_argument("--preflight-only", action="store_true",
                        help="Check inputs and compile the installer dependencies only")
    args = parser.parse_args()
    require(sys.version_info >= (3, 11) and sys.platform == "linux" and os.getuid() != 0,
            "use Python 3.11+ as a regular Linux user")
    out = output_directory(args.output) if args.output else None
    inputs = args.inputs.resolve(strict=True)
    workspace = args.workspace.resolve(strict=True)
    stock = args.stock_kernel.resolve(strict=True)
    lab = workspace / "lab"
    require(lab.resolve() == lab and lab.is_dir(), "missing Linux workspace")
    if not args.preflight_only:
        require(shutil.disk_usage(lab).free >= 65 * 1024**3, "need 65 GiB of Linux scratch space")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=lab, prefix="c43-rebuild-") as tmp:
        build = Build(inputs, workspace, stock, Path(tmp))
        build.preflight()
        if args.preflight_only:
            status("PASS preflight. No Android or kernel build requested.")
            return
        system = build.base_and_boot()
        system = build.framework(system)
        system = build.services(system)
        verified = build.packages(system)
        if out:
            export(verified, out)
    status("Reproduction verified. Scratch space removed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR {exc}")
