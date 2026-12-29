# SPDX-License-Identifier: Apache-2.0
"""Build and test both C4.3 boot choices against the supplied FB1 package."""

import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package import ROOTBOOT, PLAIN, release, tools

sys.path[:0] = [str(tools.parent / "scripts"), str(tools / "ctc115")]
from prepare_installer import read_fb1
import slots as s


def build(sysfile, normal, target, inputs):
    system, revision, name = release(sysfile)
    s.check(os.getuid() != 0 and target.resolve() == target and not target.exists(), "new output")
    s.check(s.sha(s.H / "slots.py") ==
            "2722fca4889b755143b9d18724a722d169e8eab0728c63c63c2ff23cd311d5f5", "guards")
    s.check(s.sha(s.H / "slot.inc") ==
            "1881d1244415279c978c429bcae4672509d47964bf862e3b328ff90b77406699", "boot updater")
    manager = (normal / "manager.img").read_bytes()
    plain = (normal / "plain.img").read_bytes()
    s.check(s.sha256(plain) == PLAIN and s.sha256(manager) == ROOTBOOT, "matching pair")
    image = read_fb1(inputs)
    s.check(s.sha256(image) == s.fb_sha, "exact TWRP fixture")
    target.mkdir(mode=0o700)
    # The historical slots module expects a recovery file, not the .tar.md5
    # container. Keep this fixture private and separate from both output ZIPs.
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        s.FB = Path(tmp) / "recovery.img"
        s.FB.write_bytes(image)
        s.SYS = sysfile
        s.sys_sha = system
        for tag, before, after in (("NoRoot", manager, plain), ("Magisk311", plain, manager)):
            dest = target / tag
            dest.mkdir()
            (dest / "boot.img").write_bytes(after)
            label = f"12L {revision} / {tag}"
            code = s.source(True).replace("R11.4 Lite / HW1 VIDC", label)
            code = code.replace("R11.4 Lite system", f"12L {revision} system")
            s.check(label in code and f"12L {revision} system" in code, "target label")
            updater = s.pkg.compile_updater(dest, code, s.header(before, after))
            path = s.pkg.archive(dest, f"{name}-BootOnly-{tag}.zip", updater, False)
            count = s.checks(dest, path, before, after)
            s.check(count == 20 and s.sha(sysfile) == system, "guard tests")
            result = dict(zip=path.name, sha256=s.sha(path), bytes=path.stat().st_size,
                          installer=s.sha256(updater), system=system, previous=s.sha256(before),
                          boot=s.sha256(after), tests=count, mode=tag, changes=["boot"])
            (dest / "report.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                               encoding="utf-8")
            print("PASS", tag, count)


if __name__ == "__main__":
    if len(sys.argv) != 4 or not os.environ.get("CTC_INPUT_ROOT"):
        sys.exit("Set CTC_INPUT_ROOT and provide system.img, boot directory and output directory.")
    build(*map(Path, sys.argv[1:]), Path(os.environ["CTC_INPUT_ROOT"]).resolve(strict=True))
