#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check 12L C4.3, C4.4 and C4.4-HD1 sources, inputs and ZIPs offline."""

import argparse
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent
RELEASE = "d6f2ef7d66d89a110ea996251c550b7e1de769ed5a1491161b041da25e0d3815"
SYSTEM = "ce2124fa6615512506538f31e9bb8121ced950290e0bb024abd295c0cc25eb96"
MEMORY_RELEASE = "7aa82e8fc3f2b425b3f28f10871e9841a2bed2842fea4b34405860a64ff45d5c"
MEMORY_SYSTEM = "255f6e511806fafe634fec4faba05ae4da74288b4af723fa9ff5ed239da6c18b"
HD1_REPORTS = "research/Camera-HD1/verification"
HD1_MANIFEST = "1cd3f8fd617ca54b4f4eee4209469a6829dfd331a24d51dcc87f483bea7cb6fd"
VERSIONS = ("C4.3", "C4.4", "C4.4-HD1")
CERT_TREE = "551f5b8594cfa8c34a514f62384cc66c19f02c6f"
SOURCE_DIRS = ("android", "kernel", "legacy", "licenses", "manifests", "recovery",
               "research", "scripts", "sources", "tests", "tools")
SOURCE_INDEX = "manifests/sources.sha256"
EXCLUDED_SUFFIXES = {
    ".apk", ".bin", ".class", ".db", ".dex", ".dll", ".exe", ".gz", ".img",
    ".jar", ".jks", ".key", ".keystore", ".log", ".mp4", ".o", ".p12", ".pem",
    ".pfx", ".pk8", ".so", ".sqlite", ".tar", ".xz", ".zip",
}
EXCLUDED_FILES = {
    "adbkey", "adbkey.pub", "adb_keys", "id_rsa", "id_ed25519", "local.properties",
    "keystore.properties", "wificonfigstore.xml", "wpa_supplicant.conf",
}


def require(value, message):
    if not value:
        raise ValueError(str(message))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def local(root, name):
    rel = PurePosixPath(name)
    require(rel.parts and name == str(rel) and not rel.is_absolute() and
            not {part.lower() for part in rel.parts} & {".git", ".repo", ".."} and
            all(part[-1] not in " ." for part in rel.parts) and "\\" not in name and ":" not in name,
            f"unsafe path {name}")
    path = root / name
    require(path.is_relative_to(root) and not path.is_symlink() and path.resolve() == path,
            f"redirected path {name}")
    return path


def checked(path, info):
    require(path.is_file() and path.stat().st_size == info["size"], f"missing or wrong size {path}")
    require(sha(path) == info["sha256"], f"SHA-256 mismatch {path}")


def load(name):
    return json.loads(local(ROOT, name).read_bytes())


def android():
    index = load("android/source-index.json")
    manifest = ROOT / "android/all-source-commits.xml"
    require(sha(manifest) == index["manifest_sha256"], "Android manifest SHA-256")
    projects = ET.parse(manifest).findall("project")
    paths = {item.attrib["path"] for item in projects}
    require(len(paths) == len(projects) == index["project_count"] == 1077, "Android project count")
    require(all(re.fullmatch("[0-9a-f]{40}", item.attrib["revision"]) for item in projects),
            "unpinned Android project")
    files, external = index["files"], index["external"]
    require(len(files) == 88 and len(external) == 90 and not files.keys() & external.keys(),
            "unexpected Android overlay layout")
    require(index["product"] == "lineage_fortunaltectc-userdebug", "product mismatch")
    for name, item in {**files, **external}.items():
        path = local(ROOT / "android/overlay", name)
        require(item["mode"] in (0o644, 0o755) and re.fullmatch("[a-f0-9]{64}", item["after"]), name)
        require(item["before"] is None or re.fullmatch("[a-f0-9]{64}", item["before"]), name)
        if name in files:
            checked(path, {"size": item["size"], "sha256": item["after"]})
        else:
            require(not path.exists(), "keep external blobs outside the repository " + name)
    resources = ET.parse(ROOT / "android/launcher/res/values/config.xml")
    hidden = resources.findall("string-array[@name='filtered_components']/item")
    require([node.text for node in hidden] == [
        "org.fcitx.fcitx5.android/org.fcitx.fcitx5.android.ui.main.MainActivity"
    ], "unexpected launcher filtering")
    print(f"PASS Android {len(paths)} projects, {len(files)} sources, {len(external)} external records")


def kernel():
    plan = load("kernel/overlay.json")
    data = plan["overlays"]
    require(plan["upstream"]["sha256"] == load("manifests/build-inputs.json")["stock_kernel"]["sha256"],
            "upstream kernel input")
    parents = {"common": None, "variants/r11.2": "common", "variants/hw1": "variants/r11.2",
               "variants/twrp": "common"}
    require(data.keys() == parents.keys(), "kernel variants")
    total = 0
    for name, parent in parents.items():
        node = data[name]
        before = data[parent]["after"] if parent else plan["upstream"]["tree"]
        require(before == node["before"] and node["path"] == name, name)
        require(len(node["files"]) == node["count"], "file count " + name)
        folder = local(ROOT / "kernel", name)
        for filename, item in node["files"].items():
            path = local(folder, filename)
            require(sha(path) == item["sha256"], path)
            total += 1
    meta = load("kernel/board/12l-build.json")
    patches = {**meta["r2"], **meta["patches"]}
    for name, digest in patches.items():
        require(sha(local(ROOT / "kernel/patches", name)) == digest, name)
    require(sha(ROOT / "kernel/board/12l.config") == meta["hashes"]["config"], "board config")
    print(f"PASS kernel {total} source entries, {len(patches)} build inputs, 12L config")


def git_id(kind, data):
    return hashlib.sha1(kind + b" " + str(len(data)).encode("ascii") + b"\0" + data,
                        usedforsecurity=False).digest()


def certificates():
    folder = ROOT / "tools/next/ctc_display12/roots43"
    tree = bytearray()
    fingerprints = set()
    for path in sorted(folder.iterdir()):
        require(path.is_file() and not path.is_symlink() and re.fullmatch("[0-9a-f]{8}[.]0", path.name),
                path)
        raw = path.read_bytes()
        match = re.findall(rb"-----BEGIN CERTIFICATE-----\s*(.*?)-----END CERTIFICATE-----", raw, re.S)
        require(len(match) == 1, path)
        der = base64.b64decode(b"".join(match[0].split()), validate=True)
        fingerprints.add(hashlib.sha256(der).digest())
        tree += b"100644 " + path.name.encode("ascii") + b"\0" + git_id(b"blob", raw)
    require(len(fingerprints) == 120 and git_id(b"tree", tree).hex() == CERT_TREE, "AOSP CA tree")
    print("PASS 120 unique public roots, pinned AOSP Git tree")


def source_files():
    for name in SOURCE_DIRS:
        root = local(ROOT, name)
        require(root.is_dir(), f"missing source directory {name}")
        # Path ordering depends on the host OS. Compare case-sensitive components.
        for path in sorted(root.rglob("*"), key=lambda p: p.parts):
            require(not path.is_symlink(), path)
            if "__pycache__" in path.relative_to(ROOT).parts or path.suffix == ".pyc":
                continue
            if path.is_file() and path != ROOT / SOURCE_INDEX:
                yield path


def syntax_and_files():
    """Hash the same bytes we inspected. No second scan of the source tree."""
    count = 0
    hashes = {}
    seen = set()
    private = re.compile(rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")
    for path in source_files():
        name = path.relative_to(ROOT).as_posix()
        require(name.casefold() not in seen, f"case collision {name}")
        seen.add(name.casefold())
        require(not any(c in name for c in "\r\n\\:"), f"non-portable filename {name}")
        require(path.suffix.lower() not in EXCLUDED_SUFFIXES and
                path.name.lower() not in EXCLUDED_FILES and
                not path.name.lower().startswith(".env"), f"local or generated file {name}")
        blob = path.read_bytes()
        require(b"\0" not in blob and not private.search(blob), f"binary or private key {name}")
        if path.suffix == ".py":
            compile(blob, str(name), "exec")
            count += 1
        hashes[name] = hashlib.sha256(blob).hexdigest()
    print(f"PASS {count} Python files compiled in memory, source content checks")
    return hashes


def snapshot(hashes):
    rows = {}
    for line in local(ROOT, SOURCE_INDEX).read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        require(name not in rows and re.fullmatch("[0-9a-f]{64}", digest), name)
        rows[name] = digest
    for name, digest in hashes.items():
        require(rows.pop(name, None) == digest, "source changed or added " + name)
    require(not rows, "missing source file " + next(iter(rows), ""))
    print(f"PASS exact snapshot of {len(hashes)} source and manifest files")


def write_snapshot(hashes):
    """Publish a new index only after all requested checks succeeded."""
    target = local(ROOT, SOURCE_INDEX)
    data = "".join(f"{digest}  {name}\n" for name, digest in hashes.items()).encode("utf-8")
    if target.is_file() and target.read_bytes() == data:
        print("Source snapshot already current")
        return
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".snapshot-") as tmp:
        staged = Path(tmp) / target.name
        staged.write_bytes(data)
        staged.replace(target)
    print(f"Updated {SOURCE_INDEX} with {len(hashes)} files")


def verify_memory(packages, device):
    full = packages["full"]
    system = full["system"]
    old = load("manifests/release-c4.3.json")
    for name, row in packages.items():
        require(row["entries"]["boot.img"] == old[name]["entries"]["boot.img"] and
                row["tests"] == (38 if name == "full" else 20),
                "boot or installer test mismatch")
    graphics = load("manifests/hwui-c4.4.json")
    require(graphics["parent"] == SYSTEM and graphics["system"] == system
            and graphics["channel"] == "12L-C4.4"
            and [f["file"] for f in graphics["edits"]] == ["/system/lib/libhwui.so",
                                                            "/system/build.prop"]
            and graphics["edits"][0]["new"] == device["libhwui_sha256"], "HWUI record")
    require(device["boot_preserved"] and device["recovery_unchanged"] and
            device["boot_sha256"] == full["entries"]["boot.img"]["sha256"] and
            device["running_system_verified"] and device["installer"]["reverse_preflight"],
            "unexpected partition record")
    memory = load("manifests/memory-c4.4.json")
    require(memory["channel"] == graphics["channel"] == device["channel"] and
            memory["board"] == device["model"] and memory["rev"] == device["rev"] and
            memory["timeline"][-1]["factory_defaults"] and
            all(row["pinyin"] and row["same_processes"]
                for row in memory["meminfo"] + memory["timeline"]), "memory checks")


def verify_hd1(full, device):
    image = load(f"{HD1_REPORTS}/image-hd1.json")
    system = full["system"]
    installer = device["installer"]
    camera = device["camera"]
    require(device["previous_package_sha256"] == MEMORY_RELEASE and
            device["previous_system_sha256"] == image["parent"] == MEMORY_SYSTEM and
            device["running_system_sha256"] == image["system"] == system and
            device["write_bytes"] == image["size_bytes"] == full["entries"]["system.img"]["size"] and
            device["channel"] == image["channel"] == "12L-C4.4-HD1", "HD1 system readback")
    require(device["full_image_installed"] and device["running_system_verified"] and
            device["boot_preserved"] and device["recovery_unchanged"] and
            device["boot_sha256"] == full["entries"]["boot.img"]["sha256"] and
            installer["exit"] == 0 and not installer["data_wipe"] and
            installer["written_partitions"] == ["system"] and installer["boot_reused"] and
            not device["pending_recovery_request"], "HD1 installation")
    require(camera["mapped_sha256"] ==
            {path: row["sha256"] for path, row in image["abi"].items()} and
            camera["inode_match"] and camera["temporary_bind_mounts"] == 0,
            "HD1 loaded libraries")


def release(version="C4.3"):
    require(version in VERSIONS, "unknown version")
    if version == "C4.4-HD1":
        # The phone trial and the subsequent full installation have separate records.
        manifest = local(ROOT, f"{HD1_REPORTS}/release-hd1.json").read_bytes()
        require(hashlib.sha256(manifest).hexdigest() == HD1_MANIFEST, "HD1 release manifest")
        packages = json.loads(manifest)
        device = load(f"{HD1_REPORTS}/install-hd1.json")
        expected, system = packages["full"]["sha256"], packages["full"]["system"]
    else:
        packages = load(f"manifests/release-{version.lower()}.json")
        device = load(f"manifests/device-{version.lower()}.json")
        expected, system = (RELEASE, SYSTEM) if version == "C4.3" else (MEMORY_RELEASE, MEMORY_SYSTEM)
    require(set(packages) == {"full", "Magisk311", "NoRoot"}, "package inventory")
    full = packages["full"]
    require(expected == full["sha256"] == device["package_sha256"], "package reference")
    require(system == full["entries"]["system.img"]["sha256"] == device["system_sha256"],
            "system reference")
    require(all(row["system"] == system and f"-{version}-" in row["zip"]
                for row in packages.values()), "mixed package versions")
    require(full["entries"]["boot.img"] == packages["Magisk311"]["entries"]["boot.img"],
            "inconsistent Magisk boot")
    require(device["partition_readback"] and device["rev"] == 11 and device["sdk"] == 32,
            "device test record")
    if version == "C4.4-HD1":
        verify_hd1(full, device)
    elif version == "C4.4":
        verify_memory(packages, device)
    return packages


def verify_zip(path, packages):
    require(path.is_file(), f"missing package {path}")
    candidates = [row for row in packages.values() if path.stat().st_size == row["bytes"]]
    require(candidates, f"unknown package size {path.name}")
    digest = sha(path)
    matched = [row for row in candidates if row["sha256"] == digest]
    require(len(matched) == 1, f"package SHA-256 mismatch {path.name}")
    info = matched[0]
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        require(len(entries) == len(info["entries"]) and
                {z.filename for z in entries} == set(info["entries"]), "unexpected ZIP members")
        for entry in entries:
            expected = info["entries"][entry.filename]
            require(entry.file_size == expected["size"], entry.filename)
            with archive.open(entry) as raw:
                require(hashlib.file_digest(raw, "sha256").hexdigest() == expected["sha256"],
                        entry.filename)
    print("PASS", info["zip"], digest)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rom", type=Path, action="append", default=[],
                     help="Local ZIP for " + ", ".join(VERSIONS) + " (repeatable)")
    cli.add_argument("--inputs", type=Path, help="Check external release and installer inputs")
    cli.add_argument("--workspace", type=Path, help="Check three Linux workspace inputs")
    cli.add_argument("--stock-kernel", type=Path, help="Check upstream kernel tar.gz")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--snapshot", action="store_true", help="Require unchanged source files")
    mode.add_argument("--write-snapshot", action="store_true",
                      help="Regenerate manifests/sources.sha256 after successful checks")
    args = cli.parse_args()
    require(sys.version_info >= (3, 11), "Python 3.11+ required")
    android()
    kernel()
    certificates()
    hashes = syntax_and_files()
    if args.snapshot:
        snapshot(hashes)
    packages = {f"{version}/{key}": item for version in VERSIONS
                for key, item in release(version).items()}
    for path in args.rom:
        verify_zip(path, packages)
    inputs = load("manifests/build-inputs.json")
    for key, folder in (("inputs", args.inputs), ("workspace", args.workspace)):
        if folder:
            for name, spec in inputs[key].items():
                checked(local(folder.resolve(strict=True), name), spec)
            print(f"PASS {key} {len(inputs[key])} files")
    if args.stock_kernel:
        checked(args.stock_kernel, inputs["stock_kernel"])
        print("PASS stock kernel archive")
    if args.write_snapshot:
        write_snapshot(hashes)
    print("OK SM-G5309W / Rev11 / 12L " + " + ".join(VERSIONS))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, SyntaxError, KeyError, ET.ParseError, zipfile.BadZipFile) as exc:
        sys.exit(f"ERROR {exc}")
