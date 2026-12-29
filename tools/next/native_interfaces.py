#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build the pin-compatible vendor API group as a unit. No firmware changes."""
from native_profile import src,once
from pathlib import Path
import os,hashlib,json,shutil
assert src.resolve()==Path(os.environ['LAB'])/'native64/tree'
up=Path(os.environ['TOP'])/'kernel18'
imports=json.loads(Path('imports07.json').read_bytes())
for p in ['include/uapi/linux/fips_status.h','drivers/soc/qcom/scm.c','include/soc/qcom/scm.h']:
    f=up/p; out=src/p
    assert f.is_file() and not f.is_symlink() and not out.is_symlink()
    shutil.copyfile(f,out)
    imports[p]=hashlib.sha256(out.read_bytes()).hexdigest()
Path('imports08.json').write_text(json.dumps(imports,indent=2,sort_keys=True)+'\n')
# The ION client constructor of 3.10.28 has an extra heap mask parameter.
once(src/'drivers/misc/qseecom.c','msm_ion_client_create("qseecom-kernel")','msm_ion_client_create(-1, "qseecom-kernel")')
for p in ['drivers/misc/qseecom.c']:
    f=src/p
    s=f.read_text()
    assert 'U32_MAX' in s
    f.write_text(s.replace('U32_MAX','((u32)~0U)'))
once(src/'include/linux/msm-sps.h','(((flags & 0xF) << 32) | addr)','((((phys_addr_t)flags & 0xF) << 32) | addr)')

