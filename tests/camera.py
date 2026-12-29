#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the original ARMv7 camera queue tests on a restored R11.2 kernel tree."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_kernel import require, restore, sha

GENERATED = {
    "test-vb2": "f922debbe19dadd33077c6881c5995d7776191eb1ee38d4135a28b49e4249246",
    "test-flow": "06661963b0dd9cfec5555372fb5335a889d653bd4ff4f079761abf68310dbc31",
}


def streamon(source, name):
    signature = f"static int {name}("
    require(source.count(signature) == 1, signature)
    start = source.index(signature)
    return source[start:source.index("\n}", start) + 2]


def run(archive, workspace, workdir):
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    require(shutil.disk_usage(workdir).free >= 2 * 1024**3, "need 2 GiB temporary space")
    cross = workspace / "cross"
    require((cross / "usr/bin/arm-linux-gnueabi-gcc").is_file(), "missing ARM compiler")
    with tempfile.TemporaryDirectory(dir=workdir, prefix="ctc-camera-") as temp:
        # The archived tests expect ~/g5309w. Give them a temporary home with
        # only the pinned kernel, a toolchain link and their own scratch files.
        home = Path(temp)
        top = home / "g5309w"
        work = top / "build/review-ctc-cpp"
        work.mkdir(parents=True)
        (top / "cross").symlink_to(cross, target_is_directory=True)
        restore(archive, top / "kernel28r", "r11.2")
        for name in ("test-flow.py", "test-vb2.py", "abi-extra/media/msmb_generic_buf_mgr.h"):
            dest = work / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "legacy/camera" / name, dest)
        env = dict(os.environ, HOME=str(home), TOP=str(top), PYTHONDONTWRITEBYTECODE="1")
        env["PATH"] = str(cross / "usr/bin") + os.pathsep + os.environ["PATH"]
        env["LD_LIBRARY_PATH"] = str(cross / "usr/lib/x86_64-linux-gnu")
        # This fixture reproduces the original busy queue, then exercises its
        # proposed fix. The first assertion must see the pre-fix streamon.
        rel = "drivers/media/platform/msm/camera_v2/camera/camera.c"
        path = top / "kernel28r" / rel
        released = path.read_text(encoding="utf-8")
        common = ROOT / "kernel/common" / rel
        plan = json.loads((ROOT / "kernel/overlay.json").read_bytes())
        require(sha(common) == plan["overlays"]["common"]["files"][rel]["sha256"], rel)
        before = common.read_text(encoding="utf-8")
        fn = "camera_v4l2_streamon"
        require(before.replace(streamon(before, fn), streamon(released, fn)) == released,
                "unexpected changes outside streamon")
        shutil.copyfile(common, path)
        for name, expected in GENERATED.items():
            subprocess.run([sys.executable, "-IBu", work / (name + ".py")],
                           env=env, cwd=work, check=True)
            require(sha(work / (name + ".c")) == expected, f"generated source differs {name}")
        fixture = (work / "test-vb2.c").read_text(encoding="utf-8")
        candidate = streamon(fixture, "candidate_streamon").replace("candidate_streamon", fn)
        require(candidate.split() == streamon(released, fn).split(), "streamon differs from release")
        path.write_text(released, encoding="utf-8")
        require(sha(path) == plan["overlays"]["variants/r11.2"]["files"][rel]["sha256"], rel)
        subprocess.run([sys.executable, "-EBu", ROOT / "tools/test_camera_state.py"],
                       env=env, cwd=work, check=True)
    print("PASS camera queue, released streamon, power state and events. No hardware used.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Pinned upstream kernel .tar.gz")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "g5309w")
    parser.add_argument("--workdir", type=Path, default=Path("/dev/shm"))
    args = parser.parse_args()
    try:
        run(args.archive.resolve(strict=True), args.workspace.resolve(strict=True),
            args.workdir.resolve(strict=True))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR {exc}")
