#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Create the Rev11 HWUI source overlay. Never edit an Android working tree."""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = Path("frameworks/base/libs/hwui/renderthread/CanvasContext.cpp")
ORIGINAL = "0f2859c53a68436d4bbb5ea5ee63efd55a073b67c6d0d073ed00deb9433eb759"
HEADERS = {
    "IdleState.h": "822eb5de0ec228a15efa3d048f35ec33b66bdf0d3a4bae4a6295744aaf088ff0",
    "CtcIdle.inc": "60e3739961582962a89857203c5ffdcc99a5df1089efde4124fd40b84ee99f1f",
}
GUARD = "#if defined(__ANDROID__) && defined(__arm__)\n"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_checked(path, expected):
    require(path.is_file() and path.resolve() == path, f"not a regular source {path}")
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == expected, f"unexpected source {path.name}")
    return raw


def patch(raw):
    require(sha256(raw).hexdigest() == ORIGINAL, "expected Rev11 Android 12L CanvasContext")
    text = raw.decode()
    insertions = [
        ('#include "CanvasContext.h"\n',
         '#include <android-base/properties.h>\n#include <atomic>\n#include "IdleState.h"\n'),
        ('CanvasContext* ScopedActiveContext::sActiveContext = nullptr;\n} /* namespace */\n',
         '#include "CtcIdle.inc"\n'),
        ('void CanvasContext::setSurface(ANativeWindow* window, bool enableTimeout) {\n    ATRACE_CALL();\n',
         '    const bool ctcHadSurface = hasSurface();\n'),
        ('        mNativeSurface = nullptr;\n    }\n    setupPipelineSurface();\n',
         '    if (ctcHadSurface != hasSurface()) {\n'
         '        ctcSurfaceChange(mRenderThread, ctcHadSurface, hasSurface());\n'
         '    }\n'),
        ('    if (level >= TRIM_MEMORY_COMPLETE) {\n',
         '        if (ctcIdleDelay() && RenderThread::isCurrent()) sCtcIdle.cancel();\n'),
    ]
    for anchor, code in insertions:
        require(text.count(anchor) == 1, "mismatched anchor")
        text = text.replace(anchor, anchor + GUARD + code + '#endif\n')
    return text.encode()


def generate(base, overlay):
    require(base.is_dir() and base.resolve() == base, "absolute Android source directory")
    require(overlay.is_dir() and overlay.resolve() == overlay, "fresh absolute overlay")
    require(not base.is_relative_to(overlay) and not overlay.is_relative_to(base), "separate trees")
    files = {name: read_checked(HERE / name, h) for name, h in HEADERS.items()}
    files[SOURCE.name] = patch(read_checked(base / SOURCE, ORIGINAL))
    dst = overlay / SOURCE.parent
    require(dst.resolve() == dst and not dst.exists(), "overlay already populated or linked")
    dst.mkdir(parents=True)
    for name, data in files.items():
        with (dst / name).open("xb") as f:
            f.write(data)
        print("HWUI", name, sha256(data).hexdigest())


if __name__ == "__main__":
    require(len(sys.argv) == 3, "usage: trim44.py ANDROID_TREE EMPTY_OVERLAY")
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
