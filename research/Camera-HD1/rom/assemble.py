#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Internal subprocess for an isolated HD1 release. See release.py."""
from pathlib import Path
import os
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from image import RESULT, VERSION
from build import check, sha


def main(repo, mode, image):
    check(__debug__ and sys.platform == "linux" and os.getuid() != 0, "unprivileged Linux")
    inputs = Path(os.environ["CTC_INPUT_ROOT"]).resolve(strict=True)
    work = Path.cwd()
    check(Path(os.environ["TOP"]).resolve() == work / "installer", "installer root")
    check(image.name == "system.img" and image.resolve() == image and image.is_file()
          and sha(image) == RESULT, "exact offline HD1 image")
    sys.path.insert(0, str(repo / "tools/next/ctc_trial12"))
    import package
    # Register one immutable image locally. Never change the stable builder or
    # accept a user-supplied digest for an installer.
    check(RESULT not in package.PRODUCTS, "candidate already registered")
    package.PRODUCTS[RESULT] = VERSION
    normal = work / "normal"
    if mode == "full":
        package.package(image, normal / "manager.img",
                        inputs / "SM-G5309W-R11.4-Lite-HW1", work / "release")
    elif mode == "boot":
        import options
        options.build(image, normal, work / "options", inputs)
    else:
        raise ValueError(mode)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True), sys.argv[2], Path(sys.argv[3]))
