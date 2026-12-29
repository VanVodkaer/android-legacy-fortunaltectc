#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Use matching upstream driver sources, including their original self-tests."""
from native_profile import src,once
import os,hashlib,json,shutil
from pathlib import Path
assert src.resolve()==Path(os.environ['LAB'])/'native64/tree'
up=Path(os.environ['TOP'])/'kernel18'
imports=json.loads(Path('imports08.json').read_bytes())
d='drivers/char/hw_random/'
for name in ['msm_rng','fips_drbg','ctr_drbg','msm_fips_selftest']:
    for ext in ['c','h']:
        p=d+name+'.'+ext
        f=up/p;out=src/p
        assert f.is_file() and not f.is_symlink() and not out.is_symlink()
        shutil.copyfile(f,out)
        imports[p]=hashlib.sha256(out.read_bytes()).hexdigest()
expected=next(l for l in (up/d/'Makefile').read_text().splitlines() if l.startswith('obj-$(CONFIG_HW_RANDOM_MSM)'))
once(src/d/'Makefile','obj-$(CONFIG_HW_RANDOM_MSM) += msm_rng.o',expected)
Path('imports09.json').write_text(json.dumps(imports,indent=2,sort_keys=True)+'\n')

