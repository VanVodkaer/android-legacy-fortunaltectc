#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rebuild the C4.3 SystemUI twice from R2/R3, offline, without a full ROM build."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/next" / name) for name in ("ctc_trial12", "ctc_display12")]
import quick_header
from reproduce import Build, DISPLAY, Ext4, PYTHON, restore_r3
from verify import require, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="Local R2/R3 input tree")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "g5309w")
    parser.add_argument("--workdir", type=Path, help="Existing temporary directory on Linux")
    args = parser.parse_args()
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    inputs = args.inputs.resolve(strict=True)
    workspace = args.workspace.resolve(strict=True)
    scratch = (args.workdir or workspace).resolve(strict=True)
    require(scratch.is_dir() and shutil.disk_usage(scratch).free >= 2 * 1024**3,
            "need 2 GiB of Linux scratch space")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="ctc-ui-", dir=scratch) as tmp:
        work = Path(tmp)
        base = work / "r3.ext4"
        restore_r3(inputs, base)
        original = work / "before.apk"
        original.write_bytes(Ext4(base).read("/system/system_ext/priv-app/SystemUI/SystemUI.apk"))
        require(sha(original) == quick_header.ORIGINAL, "wrong SystemUI base")
        build = Build(inputs, workspace, None, work)
        outputs = []
        for i in (1, 2):
            output = work / f"build-{i}"
            build.call(*PYTHON, DISPLAY / "quick_header.py", original, output)
            apk = output / "SystemUI.apk"
            require(sha(apk) == quick_header.RELEASE_APK, "APK release digest")
            with zipfile.ZipFile(apk) as archive:
                require(quick_header.sha(archive.read("classes.dex")) == quick_header.RELEASE_DEX,
                        "DEX release digest")
            report = json.loads((output / "report.json").read_bytes())
            require(report["changed"] == [quick_header.FILE] and report["resources_identical"],
                    "unexpected changes")
            outputs.append((apk.read_bytes(), report))
        require(outputs[0] == outputs[1], "APK or build report changed between runs")
    print("PASS two identical C4.3 SystemUI APKs", quick_header.RELEASE_APK)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(f"ERROR {exc}")
