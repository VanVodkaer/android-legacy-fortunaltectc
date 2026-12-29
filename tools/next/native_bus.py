#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from native_profile import src,once
from pathlib import Path
import re,os,shutil,json,hashlib
assert src.resolve()==Path(os.environ['LAB'])/'native64/tree'
d=src/'drivers/platform/msm/msm_bus'
f=d/'msm_bus_arb.c'
def replace(s,a,b,n=1):
    assert s.count(a)==n,(a,s.count(a),n)
    return s.replace(a,b)
s=f.read_text()
s=replace(s,'static DEFINE_MUTEX(msm_bus_lock);','''#include <linux/idr.h>
/* Callers store 32-bit handles. Use IDs on this 64-bit kernel, never
 * addresses. All accesses are serialized by the original bus mutex. */
static DEFINE_IDR(ctc_bus_clients);
static DEFINE_MUTEX(msm_bus_lock);''')
s=replace(s,'int src, dest, nfab;', 'int src, dest, nfab, handle;')
s=replace(s,'\tclient->pdata = pdata;\n\tclient->curr = -1;','''	handle = idr_alloc_cyclic(&ctc_bus_clients, client, 1, 0, GFP_KERNEL);
	if (handle < 0)
		goto err;
	client->pdata = pdata;
	client->curr = -1;''')
s=replace(s,'MSM_BUS_ERR("Invalid Pnode ptr!\\n");\n\t\t\tcontinue;', 'MSM_BUS_ERR("Invalid Pnode ptr!\\n");\n\t\t\tgoto err;')
s=replace(s,'(uint32_t)client','(uint32_t)handle',4)
s=replace(s,'\treturn (uint32_t)(client);\nerr:\n\tkfree(client->src_pnode);','''	return handle;
err:
	if (handle > 0)
		idr_remove(&ctc_bus_clients, handle);
	kfree(client->src_pnode);''')
s=replace(s,'static int update_request_legacy(uint32_t cl, unsigned index)','static int ctc_bus_update_locked(uint32_t cl, unsigned index)')
a=s.index('static int ctc_bus_update_locked(')
b=s.index('static int reset_pnodes',a)
part=s[a:b]
part=replace(part,'(uint32_t)handle','cl',2)
part=replace(part,'(struct msm_bus_client *)cl;', 'idr_find(&ctc_bus_clients, cl);')
part=replace(part,'\tmutex_lock(&msm_bus_lock);\n','')
part=replace(part,'\tmutex_unlock(&msm_bus_lock);\n','')
s=s[:a]+part+'''static int update_request_legacy(uint32_t cl, unsigned index)
{
	int ret;
	mutex_lock(&msm_bus_lock);
	ret = ctc_bus_update_locked(cl, index);
	mutex_unlock(&msm_bus_lock);
	return ret;
}

'''+s[b:]
s=replace(s,'void msm_bus_scale_client_reset_pnodes(uint32_t cl)','static void ctc_bus_reset_locked(uint32_t cl)')
s=replace(s,'(struct msm_bus_client *)(cl);','idr_find(&ctc_bus_clients, cl);',2)
a=s.index('static void unregister_client_legacy(uint32_t cl)')
b=s.index('void msm_bus_arb_setops_legacy',a)
part=s[a:b]
part=replace(part,'\tstruct msm_bus_client *client = idr_find(&ctc_bus_clients, cl);\n\tbool warn = false;\n\tif (IS_ERR_OR_NULL(client))\n\t\treturn;', '''	struct msm_bus_client *client;
	bool warn = false;

	mutex_lock(&msm_bus_lock);
	client = idr_find(&ctc_bus_clients, cl);
	if (!client) {
		mutex_unlock(&msm_bus_lock);
		return;
	}''')
part=replace(part,'\tmutex_lock(&msm_bus_lock);\n\tmsm_bus_scale_client_reset_pnodes(cl);','\tctc_bus_reset_locked(cl);\n\tidr_remove(&ctc_bus_clients, cl);')
part=replace(part,'msm_bus_scale_client_update_request(cl, 0);','ctc_bus_update_locked(cl, 0);',2)
s=s[:a]+'''void msm_bus_scale_client_reset_pnodes(uint32_t cl)
{
	mutex_lock(&msm_bus_lock);
	ctc_bus_reset_locked(cl);
	mutex_unlock(&msm_bus_lock);
}

'''+part+s[b:]
f.write_text(s)
f=src/'drivers/power/qcom/msm-pm.c'
once(f,'for (j = 0; j < MSM_PC_NUM_COUNTERS; j++)','for (j = 0; j < ARRAY_SIZE(counter_name); j++)')
f=src/'drivers/thermal/msm_thermal.c'
for name in ['vdd_rstr_en_show','vdd_rstr_reg_value_show','vdd_rstr_reg_level_show','psm_reg_mode_show']:
    once(f,'static int '+name+'(', 'static ssize_t '+name+'(')
once(f,'uint32_t cpu = (uint32_t)hcpu;','uint32_t cpu = (uint32_t)(unsigned long)hcpu;')
f=src/'drivers/media/radio/radio-iris.c'
once(f,'(void *)ctrl->value,','(void __user *)(unsigned long)(u32)ctrl->value,')
# Upstream Qualcomm/Samsung ARM64 device interfaces and their native compat
# translation units from the local Lineage 18 kernel, pinned by source manifest.
up=Path(os.environ['TOP'])/'kernel18'
imports=['drivers/crypto/msm/'+p for p in ['qce50.c','qce50.h','qce.h','qcedevi.h','qcedev.c','compat_qcedev.c','qcryptohw_50.h','qce_ota.h']]
imports+=['drivers/misc/'+p for p in ['qseecom.c','qseecom_kernel.h','qseecom_legacy.h','compat_qseecom.c']]
imports+=['include/uapi/linux/'+p for p in ['qcedev.h','qseecom.h','compat_qcedev.h','compat_qseecom.h']]
imports+=['include/linux/qcrypto.h','include/soc/qcom/qseecomi.h']
hashes={}
for p in imports:
    orig=up/p; dst=src/p
    assert orig.is_file() and not orig.is_symlink() and not dst.is_symlink()
    shutil.copyfile(orig,dst)
    hashes[p]=hashlib.sha256(dst.read_bytes()).hexdigest()
Path('imports07.json').write_text(json.dumps(hashes,indent=2,sort_keys=True)+'\n')
for file,config,target in [('misc','QSEECOM','qseecom'),('crypto/msm','CRYPTO_DEV_QCEDEV','qcedev')]:
    f=src/'drivers'/file/'Makefile'
    with f.open('a') as w:
        w.write('\nifdef CONFIG_COMPAT\nobj-$(CONFIG_'+config+') += compat_'+target+'.o\nendif\n')
print('Updated the bus, thermal, power and FM interface units, imported',len(hashes),'upstream files')

