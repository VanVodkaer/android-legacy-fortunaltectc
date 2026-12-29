#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Restore the tracked Linux 3.10 trees or build the C4.3 ARMv7 board kernel."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1] / "kernel"
BASE_SHA = "8f717226e37989524762be979751bde5e30416e4c92ffc9906ecec3f40e2f567"
PLANS = {
    "common": ["common"],
    "twrp": ["common", "variants/twrp"],
    "r11.2": ["common", "variants/r11.2"],
    "hw1": ["common", "variants/r11.2", "variants/hw1"],
}
BOARD_OUTPUTS = {
    "zImage": "arch/arm/boot/zImage",
    "Image": "arch/arm/boot/Image",
    "System.map": "System.map",
    "config": ".config",
    "vmlinux": "vmlinux",
}


def require(ok, message):
    if not ok:
        raise ValueError(str(message))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def child(root, name):
    path = root / name
    require(path.is_relative_to(root) and path.resolve() == path and ".." not in path.parts, name)
    return path


def tree_digest(root):
    # Filesystem modes of the overlay on Windows are deliberately ignored. Only
    # executable bits in the upstream tar and in the checked manifest matter.
    rows = {}
    for directory, subdirs, files in os.walk(root):
        parent = Path(directory)
        links = [name for name in subdirs if (parent / name).is_symlink()]
        for path in (parent / name for name in files + links):
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                require(path.resolve().is_relative_to(root), rel)
                rows[rel] = ["link", os.readlink(path)]
            else:
                require(path.is_file(), rel)
                rows[rel] = [bool(path.stat().st_mode & 0o111), sha(path)]
    data = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    return len(rows), hashlib.sha256(data).hexdigest()


def restore(archive, dest, variant):
    index = json.loads((ROOT / "overlay.json").read_bytes())
    stock = index["upstream"]
    require(stock["sha256"] == sha(archive) == BASE_SHA, "upstream tar.gz SHA-256 mismatch")
    dest.mkdir()
    # The exact pinned archive has a single root and six internal symlinks.
    subprocess.run(["tar", "--extract", "--gzip", "--file", archive, "--no-same-owner",
                    "--strip-components=1", "--directory", dest], check=True)
    count, current = tree_digest(dest)
    require((count, current) == (stock["count"], stock["tree"]), "stock tree mismatch")
    print("PASS stock", count, current, flush=True)
    for layer in PLANS[variant]:
        plan = index["overlays"][layer]
        require(current == plan["before"] and len(plan["files"]) == plan["count"], layer)
        folder = child(ROOT, layer)
        for name, entry in plan["files"].items():
            src, dst = child(folder, name), child(dest, name)
            require(sha(src) == entry["sha256"], "overlay mismatch " + name)
            require((sha(dst) if dst.exists() else None) == entry["before"], "conflict " + name)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            dst.chmod(0o755 if entry["executable"] else 0o644)
        count, current = tree_digest(dest)
        require((count, current) == (plan["result_count"], plan["after"]), layer)
        print("PASS", layer, count, current, flush=True)


def verify_payload(kind, image, config, symbols):
    """Compare all ARM image bytes except the identified GNU linker build ID.

    This is for non-exporting portability tests. It never patches an image or
    authorizes a ZIP. Normal builds still validate all release digests.
    """
    record = json.loads((ROOT / "board/payloads.json").read_bytes())[kind]
    data = image.read_bytes()
    note = bytes.fromhex("04 00 00 00 14 00 00 00 03 00 00 00 47 4e 55 00")
    at = record["offset"]
    require(len(data) == record["size"] and data.count(note) == 1, "ARM image structure")
    require(data[at - len(note):at] == note, "GNU note type or position")
    require(hashlib.sha256(data[:at]).hexdigest() == record["before"], "image before build ID")
    require(hashlib.sha256(data[at + 20:]).hexdigest() == record["after"], "image after build ID")
    require(sha(config) == record["config"] and sha(symbols) == record["map"], "config or System.map")
    same = data[at:at + 20].hex() == record["build_id"]
    require((sha(image) == record["image"]) == same, "inconsistent reference")
    print("PASS", kind, "Image payload, config and System.map")
    print("GNU Build ID", data[at:at + 20].hex(), "(release)" if same else "(local)")
    print("Comparison only. No image or archive exported.")
    return same


def build(archive, out, toolchain, jobs, workdir):
    require((toolchain / "ctc/arm-linux-androidkernel-ld").is_file(), "ctc linker missing")
    require((toolchain / "bin/arm-linux-androideabi-gcc-4.9.x").is_file(), "GCC 4.9 missing")
    require(shutil.disk_usage(workdir).free >= 3 * 1024**3, "need 3 GiB temporary space")
    ref = json.loads((ROOT / "board/12l-build.json").read_bytes())
    patches = ROOT / "patches"
    for name, digest in {**ref["r2"], **ref["patches"]}.items():
        require(sha(child(patches, name)) == digest, name)
    config = ROOT / "board/12l.config"
    require(sha(config) == ref["hashes"]["config"], "12L defconfig")
    with tempfile.TemporaryDirectory(dir=workdir) as tmp:
        top = Path(tmp)
        board = top / "lab/sid32"
        board.mkdir(parents=True)
        tree = board / "kernel"
        restore(archive, tree, "r11.2")
        for name in ("vidc-priority.patch", "compat32.patch", "binder-context.patch",
                     "vfs32.diff", "notify32.diff"):
            subprocess.run(["patch", "--binary", "--batch", "--forward", "--fuzz=0",
                            "-p1", "-i", patches / name], cwd=tree, check=True)
            if name == "binder-context.patch":
                binder = json.loads((patches / "binder-context.json").read_bytes())
                for path, info in binder["source"].items():
                    require(sha(child(tree, path)) == info["after"], path)
        (top / "toolchain").symlink_to(toolchain, target_is_directory=True)
        panel = "drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c"
        original = top / "kernel11b" / panel
        original.parent.mkdir(parents=True)
        shutil.copyfile(tree / panel, original)
        shutil.copyfile(patches / "brightness.patch", board / "brightness.patch")
        # Preserve the original 3.10 build environment and skip its already
        # verified binder patch. The panel patch is applied by sid_board.sh.
        recipe = (patches / "sid_board.sh").read_text()
        step = '    patch --batch --fuzz=0 -p1 -d "$d/kernel" -i "$d/binder-context.patch"'
        guard = '    test -f "$d/kernel/drivers/staging/android/ctc_async_state.h"'
        require(recipe.count(step) == 1, "sid_board.sh differs")
        script = top / "sid_board.sh"
        script.write_text(recipe.replace(step, guard))
        env = dict(os.environ, TOP=tmp, LAB=str(top / "lab"), WORK=tmp,
                   FROM_PATCH="1", CTC_INPUT_CONFIG=str(config), JOBS=str(jobs))
        subprocess.run(["bash", script], env=env, check=True)
        obj = board / "out-fixed"
        if out is None:
            verify_payload("12l", obj / "arch/arm/boot/Image", obj / ".config", obj / "System.map")
            return
        hashes = {name: sha(obj / rel) for name, rel in BOARD_OUTPUTS.items()}
        for name, actual in hashes.items():
            print("SHA256", name, actual)
            require(actual == ref["hashes"][name],
                    f"reproduction mismatch {name} (see docs/build.md, --check-only)")
        out.mkdir()
        for name, rel in BOARD_OUTPUTS.items():
            if name != "vmlinux":
                shutil.copyfile(obj / rel, out / name)
        (out / "hashes.json").write_text(json.dumps(hashes, indent=2, sort_keys=True) + "\n")
        print("PASS C4.3 ARMv7", out)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["build", "restore"])
    cli.add_argument("archive", type=Path, help="Pinned KitKat_kernel_fortunave3g .tar.gz")
    cli.add_argument("output", type=Path, nargs="?", help="A new directory on a Linux filesystem")
    cli.add_argument("--check-only", action="store_true", help="Compare kernel payload without exporting")
    cli.add_argument("--variant", choices=PLANS, help="Only for restore (default r11.2)")
    cli.add_argument("--toolchain", type=Path, help="GCC 4.9 directory with bin/ and ctc/")
    cli.add_argument("--workdir", type=Path, default=Path("/dev/shm"))
    cli.add_argument("-j", "--jobs", type=int, default=4)
    args = cli.parse_args()
    require(sys.platform == "linux" and os.getuid() != 0, "use a regular Linux account")
    require(sys.version_info >= (3, 11), "Python 3.11+ required")
    archive = args.archive.resolve(strict=True)
    require(archive.is_file(), "need a local tar.gz file")
    if args.check_only:
        require(args.action == "build" and not args.output, "--check-only requires build without output")
        out = None
    else:
        require(args.output, "provide a new output directory or use build --check-only")
        out = args.output.absolute()
        require(out.resolve() == out and not out.exists() and not out.is_symlink(), "fresh output required")
        require(out.parent.is_dir(), "create the output parent first")
    if args.action == "restore":
        restore(archive, out, args.variant or "r11.2")
    else:
        require(args.variant is None, "only the final C4.3 board is built")
        require(args.toolchain and args.jobs >= 1, "--toolchain and positive job count required")
        build(archive, out, args.toolchain.resolve(strict=True), args.jobs,
              args.workdir.resolve(strict=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR {exc}")
