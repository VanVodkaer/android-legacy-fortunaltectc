"""Temporary A/B tests for the isolated 1 GiB, 4 KiB-page Android VM only.
The first four memory thresholds and all six process importance classes stay unchanged.
"""
import components as c
import sys,os,re,hashlib
from pathlib import Path
from vendor_lab.proof import check,sha,dump,read
options={'middle':(180,240),'light':(144,180)}
def sources(kind):
    low,high=options[kind]
    p='system/memory/lmkd/lmkd.cpp'
    check(sha(c.tree/p)=='85a4ebd8c8ccba17805db11de5657fabc8cc9f4faaa98bec636757368f979c1d','lmkd input')
    old=(c.stock/'overlay'/p).read_text()
    hook='static void cmd_target(int ntargets, LMKD_CTRL_PACKET packet) {'
    feature=r'''// The 1 GiB legacy VM has an in-kernel LMK. Preserve the foreground,
// visible and perceptible floors as well as all non-matching configurations.
static bool ctc_cache_profile(int n, LMKD_CTRL_PACKET packet) {
    if (n != 6 || !low_ram_device || !use_inkernel_interface ||
        !has_inkernel_module || page_k != 4) return false;
    static const int levels[] = {0, 100, 200, 250, 900, 950};
    static const int pages[] = {18432, 23040, 27648, 32256, 55296, 80640};
    for (int i = 0; i < n; ++i) {
        struct lmk_target t;
        lmkd_pack_get_target(packet, i, &t);
        if (t.oom_adj_score != levels[i] || t.minfree != pages[i]) return false;
    }
    struct utsname kernel;
    struct sysinfo info;
    char dev[PROPERTY_VALUE_MAX], hw[PROPERTY_VALUE_MAX];
    if (uname(&kernel) || sysinfo(&info) ||
        strcmp(kernel.release, "3.10.28-ctc64-rev11-virt") ||
        strcmp(kernel.machine, "aarch64")) return false;
    uint64_t mem = (static_cast<uint64_t>(info.totalram) * info.mem_unit) >> 20;
    if (mem < 896 || mem > 1024) return false;
    property_get("ro.product.device", dev, "");
    property_get("ro.hardware", hw, "");
    return !strcmp(dev, "ctcvirt64") && !strcmp(hw, "ctcvirt");
}

'''
    a=c.once(old,'#include <sys/sysinfo.h>','#include <sys/sysinfo.h>\n#include <sys/utsname.h>')
    a=c.once(a,hook,feature+hook)
    a=c.once(a,'    last_req_tm = curr_tm;\n','''    last_req_tm = curr_tm;
    const bool ctc_tuned = ctc_cache_profile(ntargets, packet);
    if (ctc_tuned) ALOGI("CTC_CACHE_TEST pages4K @LOW@ @HIGH@ adj=900,950");
'''.replace('@LOW@',str(low*256)).replace('@HIGH@',str(high*256)))
    a=c.once(a,'        lowmem_minfree[i] = target.minfree;',f'''        if (ctc_tuned && i == 4) target.minfree = {low*256};
        if (ctc_tuned && i == 5) target.minfree = {high*256};
        lowmem_minfree[i] = target.minfree;''')
    yield p,old,a
def build(name,kind,dry):
    check(kind in options and re.fullmatch('obj[0-9]{2}',name),'args')
    c.modules=[('lmkd','system/memory/lmkd',c.a64,'lmkd','bin/lmkd')]
    c.sources=lambda: sources(kind)
    w=c.area/name
    if not w.exists():
        c.stage(w,c.area/'graph02')
        dump(w/'tune.json',dict(kind=kind,cache_mib=options[kind]))
    check(w.resolve()==w and read(w/'tune.json')['kind']==kind,'output')
    c.run(w,2,dry)
if __name__=='__main__':build(sys.argv[1],sys.argv[2],'--dry' in sys.argv[3:])
