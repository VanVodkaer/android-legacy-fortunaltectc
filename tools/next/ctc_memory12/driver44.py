#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build C4.4 on an exact, offline Rev11 C4.3 raw image. No ADB or block devices."""
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from hashlib import sha256, file_digest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
sys.path.insert(0, str(TOOLS))
from raw_ext4 import Ext4
from bootimage import require

PARENT = "ce2124fa6615512506538f31e9bb8121ced950290e0bb024abd295c0cc25eb96"
ORIGINAL = "47c6d10c4418d8d341e9da169bb65d32a0f252d7e04ee6a057d5e0d106bf534b"
PROP = "4bdd95e5af80e5c2987e108f109d976ef21824883e2489c7876abd1ebe874a04"
COMPILED = "abc80abff33f150ff897c71b5a1c952abaa8d50a7fb9a0af9276b1008198afa9"
INSTALLED = "5f1be984255b26a094931fc797c2ae508a310f643603f43ef4fd76baaf4200cb"
RESULT = "255f6e511806fafe634fec4faba05ae4da74288b4af723fa9ff5ed239da6c18b"
HWUI = "/system/lib/libhwui.so"
BP = "/system/build.prop"
LIBC = "/system/apex/com.android.runtime/lib/bionic/libc.so"
LENGTH = 1468006400
BLOCK = 4096


def digest(data):
    return sha256(data).hexdigest()


def filehash(path):
    require(path.is_file() and path.resolve() == path, "regular absolute file")
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def inspect(path):
    text = subprocess.run(["readelf", "-Whd", "--dyn-syms", path], env=dict(os.environ, LC_ALL="C"),
                          check=True, capture_output=True, text=True)
    require(not text.stderr.strip(), "ELF warnings")
    data = text.stdout
    require(re.search(r'Machine:\s+ARM\b', data) and "ELF32" in data and
            re.search(r"Type:\s+DYN", data) and "(TEXTREL)" not in data, "ARM ELF32 shared object")
    needed = re.findall(r"\(NEEDED\).+?\[(.*?)\]", data)
    soname = re.findall(r"\(SONAME\).+?\[(.*?)\]", data)
    symbols = set()
    imports = set()
    for row in data.splitlines():
        parts = row.split()
        if (len(parts) < 8 or not re.fullmatch(r"\d+:", parts[0]) or
                parts[4] not in ("GLOBAL", "WEAK")):
            continue
        if parts[6] == "UND":
            imports.add(parts[7])
        else:
            symbols.add((parts[7], parts[3], parts[4], parts[5]))
    return needed, soname, imports, symbols


def abi(base, candidate, libc):
    old, new = inspect(base), inspect(candidate)
    require(old[:2] == new[:2] and new[1] == ["libhwui.so"] and "libc.so" in new[0],
            "shared library identity or dependencies")
    require(old[3] and old[3] == new[3], "exported interfaces changed")
    added = new[2] - old[2]
    require(added == {"getprogname@LIBC"} and old[2] <= new[2], "unexpected symbol changes")
    exports = {s[0].replace("@@", "@") for s in inspect(libc)[3]}
    require(added <= exports, "missing Bionic import")
    return dict(shared_libraries=len(new[0]), exports=len(new[3]), added_imports=sorted(added))


def fit(raw, length):
    """Keep the existing ext4 allocation. Prefer the compiler output unchanged."""
    require(raw[:6] == b"\x7fELF\x01\x01" and len(raw) > 52, "expected 32-bit little-endian ELF")
    if (len(raw) - 1) // BLOCK == (length - 1) // BLOCK:
        return raw
    # If the new ELF crosses the final block boundary, recompress only the
    # non-allocated mini debug section, retaining every uncompressed symbol.
    # The section table is the last item in both files. Place it at the old
    # file's end, with zero alignment padding after the XZ stream.
    table, = struct.unpack_from("<I", raw, 32)
    size, count, names = struct.unpack_from("<HHH", raw, 46)
    require(size == 40 and count > 1 and names < count and table + count * size == len(raw),
            "section table")
    sections = [struct.unpack_from("<10I", raw, table + i * size) for i in range(count)]
    strings = sections[names]
    last = sections[-1]
    begin, end = last[4], last[4] + last[5]
    name = strings[4] + last[0]
    require(raw[name:name + 15] == b".gnu_debugdata\0" and last[1:4] == (1, 0, 0)
            and 0 <= table - end < 4 and not any(raw[end:table]), "expected debug section")
    require(all(s[1] == 8 or s[4] + s[5] <= begin for s in sections[:-1]), "section overlap")
    phoff, = struct.unpack_from("<I", raw, 28)
    entsize, num = struct.unpack_from("<HH", raw, 42)
    require(entsize == 32 and num > 0, "program headers")
    for idx in range(num):
        ph = struct.unpack_from("<8I", raw, phoff + idx * entsize)
        require(ph[1] + ph[4] <= begin, "debug section used at runtime")
    symbols = lzma.decompress(raw[begin:end], format=lzma.FORMAT_XZ, memlimit=64 << 20)
    require(symbols.startswith(b"\x7fELF") and len(symbols) < 8 << 20, "mini ELF")
    packed = lzma.compress(symbols, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC32,
                           filters=[dict(id=lzma.FILTER_LZMA2, preset=6, dict_size=1 << 20)])
    newtab = length - count * size
    require(newtab % 4 == 0 and begin + len(packed) <= newtab, "unchanged ext4 footprint")
    out = bytearray(raw[:begin] + packed)
    out.extend(bytes(newtab - len(out)))
    out.extend(raw[table:])
    struct.pack_into("<I", out, 32, newtab)
    struct.pack_into("<I", out, newtab + (count - 1) * size + 20, len(packed))
    require(out[:32] == raw[:32] and out[36:begin] == raw[36:begin] and len(out) == length,
            "only debug layout may change")
    require(lzma.decompress(out[begin:begin + len(packed)]) == symbols, "debug symbols changed")
    return bytes(out)


def write_member(fs, name, original, replacement, meta):
    # Raw data writes below are only into a freshly created, regular offline
    # copy. Require a complete, non-sparse extent map of a single-link file.
    require(not fs.ro and fs.path.name == "system.img" and fs.path.stat().st_nlink == 1
            and fs.path.is_file() and fs.path.stat().st_size == LENGTH, "staged raw image")
    require(fs.meta(name) == meta and fs.read(name) == original, "pinned metadata or contents")
    blocks = list(map(int, fs.cmd("blocks " + name).split()))
    require(len(set(blocks)) == len(blocks) == (len(original) + BLOCK - 1) // BLOCK
            == (len(replacement) + BLOCK - 1) // BLOCK, "unchanged allocation")
    require(all(0 < i < LENGTH // BLOCK for i in blocks), "outside data area")
    with fs.path.open("r+b") as out:
        for index, block in enumerate(blocks):
            old = original[index * BLOCK:(index + 1) * BLOCK].ljust(BLOCK, b"\0")
            new = replacement[index * BLOCK:(index + 1) * BLOCK].ljust(BLOCK, b"\0")
            out.seek(block * BLOCK)
            require(out.read(BLOCK) == old, "unexpected data or padding")
            if old != new:
                out.seek(block * BLOCK)
                require(out.write(new) == BLOCK, "short write")
    if len(replacement) != len(original):
        fs.modify([f"sif {name} size {len(replacement)}"])
    require(fs.meta(name) == meta and fs.read(name) == replacement, "staged member readback")
    return dict(file=name, old=digest(original), new=digest(replacement), size=len(replacement),
                mode=meta[0], uid=meta[1], gid=meta[2], context=meta[-1].rstrip(b"\0").decode())


def make(parent, compiled, folder):
    require(os.getuid() != 0 and parent.stat().st_size == LENGTH and filehash(parent) == PARENT,
            "exact, unmounted C4.3 reference required")
    require(filehash(compiled) == COMPILED, "unexpected compiler output")
    require(not folder.exists() and not folder.is_symlink() and folder.resolve() == folder
            and folder.parent.is_dir(), "fresh output directory")
    fs = Ext4(parent)
    old = fs.read(HWUI)
    props = fs.read(BP)
    require(digest(old) == ORIGINAL and digest(props) == PROP, "reference system files")
    current = b"ro.ctc.channel=12L-C4.3\n"
    require(props.count(current) == 1 and props.count(b"ro.ctc.channel=") == 1, "release marker")
    next_props = props.replace(current, b"ro.ctc.channel=12L-C4.4\n")
    raw = compiled.read_bytes()
    require(digest(raw) == COMPILED, "compiler output changed")
    installed = fit(raw, len(old))
    require(digest(installed) == INSTALLED and b"debug.hwui.ctc_idle_trim" in installed,
            "unsupported installed component")
    folder.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        lib = Path(tmp)
        (lib / "before").write_bytes(old)
        (lib / "after").write_bytes(installed)
        (lib / "libc").write_bytes(fs.read(LIBC))
        proof = abi(lib / "before", lib / "after", lib / "libc")
        require(inspect(lib / "after") == inspect(compiled), "unexpected ELF changes")
    dst = folder / "system.img"
    with parent.open("rb") as src, dst.open("xb") as out:
        shutil.copyfileobj(src, out, 1024 * 1024)
    require(filehash(dst) == PARENT, "source changed during copy")
    target = Ext4(dst, readonly=False)
    edits = [
        write_member(target, HWUI, old, installed,
                     ("100644", "0", "0", b"u:object_r:system_lib_file:s0\0")),
        write_member(target, BP, props, next_props,
                     ("100600", "0", "0", b"u:object_r:system_file:s0\0")),
    ]
    # debugfs may advance lifetime write counters after updating the inode
    # size. Reject any other difference in the primary ext4 superblock.
    with parent.open("rb") as src, dst.open("r+b") as out:
        a, b, off = src.read(BLOCK), out.read(BLOCK), 1024 + 0x178
        require(a[:off] == b[:off] and a[off + 8:] == b[off + 8:], "superblock changed")
        require(0 <= int.from_bytes(b[off:off + 8], "little") -
                int.from_bytes(a[off:off + 8], "little") < 4096, "write counter")
        if a != b:
            out.seek(off)
            out.write(a[off:off + 8])
    subprocess.run(["e2fsck", "-fn", dst], check=True, stdout=subprocess.DEVNULL)
    final_hash = filehash(dst)
    require(final_hash == RESULT, "C4.4 system digest")
    report = dict(parent=PARENT, edits=edits, system=final_hash, size_bytes=LENGTH,
                  channel="12L-C4.4", compiler_output=COMPILED, abi=proof)
    with (folder / "report.json").open("x") as f:
        json.dump(report, f, sort_keys=True, indent=2)
        f.write("\n")
    print("OK", report["channel"], final_hash)


if __name__ == "__main__":
    require(len(sys.argv) == 4, "usage: driver44.py BASE_SYSTEM HWUI NEW_DIR")
    make(*(Path(arg).absolute() for arg in sys.argv[1:]))
