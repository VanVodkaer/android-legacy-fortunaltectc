#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rebuild the three optional C4.4-HD1 packages from a verified C4.4. No ADB."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build import check, sha
from image import PARENT, RESULT, make

PINS = {
    "full": "e54923e27e3aed7605ae7e06824c6fda4dea89836ff40da3f00c58c1fc481e0f",
    "Magisk311": "09acdcd5445d56c0159360cb1365a4ca817569155cee668c84300c5f77a43e4b",
    "NoRoot": "60966e48de79f80964c3c3a8877543bae4b79706da1b1778b93de2596faa6de1",
}


def inventory(root, spec):
    """Verify reports and archives with both ZIP and decompressed member hashes."""
    from verify import verify_zip
    check(set(PINS) == set(spec), "missing release entry")
    verified = []
    for tag, digest in PINS.items():
        d = root / "release" if tag == "full" else root / "options" / tag
        row = json.loads((d / "report.json").read_bytes())
        ref = spec[tag]
        check(ref["sha256"] == digest and ref["system"] == RESULT, tag)
        check(ref["tests"] == (38 if tag == "full" else 20), tag + " tests")
        check(all(row[k] == ref[k] for k in ("zip", "sha256", "tests", "system", "changes",
                                              "boot", "mode", "bytes", "installer")), tag + " report")
        path = d / row["zip"]
        check(path.name == row["zip"] and path.resolve() == path and path.is_file(), path)
        verify_zip(path, {tag: ref})
        verified.append((path, digest))
    return verified


def stable_inputs(stable, work):
    from verify import checked, release, verify_zip
    refs = release("C4.4")
    check(refs["full"]["system"] == PARENT, "base channel")
    normal = work / "normal"
    normal.mkdir()
    for tag, directory, members in (
            ("full", "Packages", {"system.img": work / "base.img", "boot.img": normal / "manager.img"}),
            ("NoRoot", "BootOptions", {"boot.img": normal / "plain.img"})):
        entry = refs[tag]
        source = stable / directory / entry["zip"]
        check(source.resolve() == source and source.is_file(), source)
        verify_zip(source, {tag: entry})
        with zipfile.ZipFile(source) as z:
            for name, dest in members.items():
                with z.open(name) as src, dest.open("xb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
                checked(dest, entry["entries"][name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=HERE.parents[2])
    parser.add_argument("--inputs", required=True, type=Path, help="local HW1 and FB1 directories")
    parser.add_argument("--stable", required=True, type=Path, help="C4.4 with Packages and BootOptions")
    parser.add_argument("--pair", required=True, type=Path, help="compiled HD1 system directory")
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="new ZIPs-only directory")
    args = parser.parse_args()
    check(sys.platform == "linux" and os.getuid() != 0 and __debug__, "regular Linux account")
    repo = args.repo.resolve(strict=True)
    sys.path.insert(0, str(repo / "tools/next/ctc_trial12"))
    from reproduce import Build, PYTHON, export, output_directory
    out = output_directory(args.output)
    work = args.workspace.resolve(strict=True)
    inputs = args.inputs.resolve(strict=True)
    stable = args.stable.resolve(strict=True)
    pair = args.pair.resolve(strict=True)
    check(shutil.disk_usage(work).free >= 14 * 1024**3, "insufficient scratch space")
    spec = json.loads((HERE.parent / "verification/release-hd1.json").read_bytes())
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="ctc-hd1-", dir=work) as tmp:
        stage = Path(tmp)
        b = Build(inputs, work, None, stage)
        stable_inputs(stable, stage)
        image = make(repo, stage / "base.img", pair, stage / "current")
        b.call(*PYTHON, repo / "scripts/prepare_installer.py", inputs, work, stage / "installer")
        for tag in ("full", "boot"):
            b.call(*PYTHON, HERE / "assemble.py", repo, tag, image, TOP=stage / "installer")
        verified = inventory(stage, spec)
        check(sha(image) == RESULT and sha(stage / "base.img") == PARENT, "input changed")
        export(verified, out)
    print("PASS HD1 full and two boot options. No device accessed.")


if __name__ == "__main__":
    main()
