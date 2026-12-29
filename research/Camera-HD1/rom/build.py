#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reproduce HD1 in a private Android build. No ADB or installation code."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
VENDOR = "vendor/lib/"
WRAPPER = VENDOR + "hw/camera.msm8916.so"
PROVIDER = VENDOR + "camera.device@1.0-impl.so"
PAIR = {
    WRAPPER: "ec7dd9739744d8a62426555754f6a5b97e0bb9f48e41c6aa802bf3bc588d2a24",
    PROVIDER: "16548312b7a6c3238aceac98a13bd2b62944da096be63438ca1c07c83f03db16",
}
ORIGINAL = {
    WRAPPER: "ebeed25480268a44adb25f8abfe869ebce31540bdfa2ee768999b42e6dbde923",
    PROVIDER: "3d6f7e2a11addae40d8f1e2025f7c79760be51c369276406cf48151c96ccc38f",
    "lib/libstagefright.so": "8b055a20d4751352840e026b5d18933910d1db753a390ee3bb6878c57165002e",
    "lib/libcameraservice.so": "1de912fa3b5ab20d04910293d8dc929a7d234503586830758a9dee9c8c64e8c3",
    "lib/libmediaplayerservice.so": "ce25142879e8ee8eac26c14ac6b01bc05cce4e339ace671def2d89b75c3fece1",
}
TOOLS = {
    "build_cam12.sh": "6edcdded5c735bc739aa3e20b1cba33a461360428972d19fd16b62af6fb731d7",
    "prep_hal12.py": "7206c4af500a8d7fc60dc894435ab918e2072c0ad25ba93964c4b692b5812d07",
}


def check(ok, detail):
    if not ok:
        raise ValueError(str(detail))


def sha(file):
    with file.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def check_files(parent, expected):
    for name, digest in expected.items():
        src = parent / name
        check(src.resolve() == src and src.is_file() and sha(src) == digest, name)


def abi(file):
    data = file.read_bytes()
    check(data[:6] == b"\x7fELF\x01\x01" and data[16:20] == b"\x03\0\x28\0", "expected ELF32 ARM")
    text = subprocess.check_output(["readelf", "-W", "-d", "--dyn-syms", file],
                                   env=dict(os.environ, LC_ALL="C"), text=True)
    check("TEXTREL" not in text, "textrel")
    deps = re.findall(r"\((NEEDED|SONAME)\).*?\[(.*?)\]", text)
    names = sorted(re.findall(r"^\s*\d+:\s+\S+\s+\S+\s+\S+\s+(?:WEAK|GLOBAL)\s+"
                              r"\S+\s+(?!UND\b)\S+\s+(\S+)", text, re.M))
    check(deps and names and ("SONAME", file.name) in deps, file.name)
    return deps, names


def verify(base, changed):
    check_files(base, ORIGINAL)
    check_files(changed, PAIR)
    summary = {}
    for name, digest in PAIR.items():
        before, after = base / name, changed / name
        old = abi(before)
        check(old == abi(after), "dependency or export change: " + name)
        summary[name] = {"delta_bytes": after.stat().st_size - before.stat().st_size,
                         "exports": len(old[1]), "sha256": digest}
    print(json.dumps(summary, indent=2))
    return summary


def render(text, extra):
    anchor = 'exec nice -n 8 build/soong/soong_ui.bash --make-mode -j"${JOBS:-5}" '
    check(text.count(anchor) == 1, "build command")
    prefix, _ = text.split(anchor)
    # TOP from an unrelated Android environment can redirect compilation out
    # of the read-only overlay. Remove it in both the caller and child shell.
    prefix = prefix.replace("export TARGET_PRODUCT=", "unset TOP\nexport TARGET_PRODUCT=")
    return prefix + anchor + "camera.msm8916 camera.device@1.0-impl" + extra + "\n"


def run(repo, lab, work, jobs):
    check(sys.platform == "linux" and os.getuid() != 0, "run as a regular Linux user")
    paths = (lab, work)
    check(all(re.fullmatch(r"/[A-Za-z0-9_./-]+", str(p)) for p in paths), "simple Linux paths")
    tree = (lab / "los19").resolve(strict=True)
    check(tree.parent == lab and work != tree and tree not in work.parents, "isolated output required")
    check(not work.exists() and work.parent.is_dir(), "use a new working directory")
    check(1 <= jobs <= 32, "jobs")
    tools = repo / "tools/next/ctc_display12"
    check_files(tools, TOOLS)
    work.mkdir(mode=0o700)
    env = dict(os.environ, LAB=str(lab), CTC_CAM_WORK=str(work), JOBS=str(jobs))
    for key in ("TOP", "OUT_DIR", "CTC_BUILD_LOCK", "ANDROID_BUILD_TOP", "OUT_DIR_COMMON_BASE"):
        env.pop(key, None)
    original = (tools / "build_cam12.sh").read_text(encoding="utf8")
    out = work / "out/target/product/fortunaltectc/system"
    base = work / "baseline"
    subprocess.run([sys.executable, "-IB", tools / "prep_hal12.py"], env=env, cwd=work, check=True)
    for label, extra in [("baseline", " libstagefright libcameraservice libmediaplayerservice"),
                         ("hd1", "")]:
        if label == "hd1":
            subprocess.run([sys.executable, "-IB", HERE / "apply.py", tree, work / "port1"],
                           cwd=work, env=env, check=True)
        script = work / (label + ".sh")
        script.write_text(render(original, extra), encoding="utf8")
        subprocess.run(["bash", script], env=env, cwd=work, check=True)
        if label == "baseline":
            check_files(out, ORIGINAL)
            for name in ORIGINAL:
                target = base / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(out / name, target)
    summary = verify(base, out)
    for name in PAIR:
        dest = work / "hd1/system" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out / name, dest)
    check_files(work / "hd1/system", PAIR)
    (work / "hd1/checks.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    rebuild = sub.add_parser("build")
    rebuild.add_argument("--repo", type=Path, default=HERE.parents[2])
    rebuild.add_argument("--lab", type=Path, required=True)
    rebuild.add_argument("--work", type=Path, required=True)
    rebuild.add_argument("--jobs", type=int, default=5)
    compare = sub.add_parser("check")
    compare.add_argument("base", type=Path)
    compare.add_argument("changed", type=Path)
    args = parser.parse_args()
    if args.command == "check":
        verify(args.base.resolve(), args.changed.resolve())
    else:
        run(args.repo.resolve(), args.lab.resolve(), args.work.resolve(), args.jobs)


if __name__ == "__main__":
    main()
