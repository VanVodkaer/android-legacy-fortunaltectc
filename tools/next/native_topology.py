#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import hashlib,os,shutil,json
from pathlib import Path
from native_profile import once,src
assert src.resolve()==Path(os.environ['LAB'])/'native64/tree'
top=Path(os.environ['TOP'])
# Rev11 declares the ad-hoc interconnect with explicit links in the FDT.
# Do not ship modifications to the separate legacy topology.
p='drivers/platform/msm/msm_bus/msm_bus_arb.c'
shutil.copyfile(top/'kernel11b'/p,src/p)
f=src/'drivers/platform/msm/msm_bus/msm_bus_arb_adhoc.c'
once(f,'sizeof(struct msm_bus_client *) *\n\t\t\t\thandle_list.num_entries + NUM_CL_HANDLES,','sizeof(*t_cl_list) *\n\t\t\t\t(handle_list.num_entries + NUM_CL_HANDLES),')
once(f,'memset(&handle_list.cl_list[handle_list.num_entries], 0,','memset(&t_cl_list[handle_list.num_entries], 0,')
once(f,'\t\thandle = i + 1;','\t\thandle = i ? i : 1;')
q=top/'kernel18/drivers/firmware/qcom'
block=(q/'Kconfig').read_text().split('config MSM_TZ_LOG\n',1)[1].split('\n\n',1)[0]
once(src/'arch/arm64/Kconfig','if MACH_FORTUNA_CTC\n\nconfig MSM_DEVFREQ_CPUBW\n','if MACH_FORTUNA_CTC\n\nconfig MSM_TZ_LOG\n'+block+'\n\nconfig MSM_DEVFREQ_CPUBW\n')
f=src/'drivers/firmware/ctc-tz-log.c'
assert not f.exists()
shutil.copyfile(q/'tz_log.c',f)
once(f,'msm_ion_client_create("qsee_log")','msm_ion_client_create(-1, "qsee_log")')
with (src/'drivers/firmware/Makefile').open('a') as w:
    w.write('\nifeq ($(CONFIG_ARM64)$(CONFIG_MACH_FORTUNA_CTC),yy)\nobj-$(CONFIG_MSM_TZ_LOG) += ctc-tz-log.o\nendif\n')
imports=json.loads(Path('imports09.json').read_bytes())
imports['drivers/firmware/qcom/tz_log.c']=hashlib.sha256((q/'tz_log.c').read_bytes()).hexdigest()
Path('imports10.json').write_text(json.dumps(imports,indent=2,sort_keys=True)+'\n')

