"""Offline guarded profile for the matching board. Installed only inside the new compile directory."""
from disks import *
def board_variant(trial,target,here,edit):
    guard=target/'guard.h'
    check(sha(guard)=='c97896c2490e31f5f39e8e64f699d5b932e5a1e811440558ee37e9ddcfeed2a8','protection source')
    check(hashlib.sha256(trial.encode()).hexdigest()=='b91a73a8421e54191dc51ddbf688bd9f48a9a9f5f3f3e553fe9201c51521ea17','partition protocol')
    gate=here/'identity.h'
    check(sha(gate)=='b291e0ac68407709162f793a8f8abd2ce5ff5146caba19be7dcb01a18b4fe228','identity')
    shutil.copyfile(gate,target/gate.name)
    gs=guard.read_text()
    for old,new in (('#include <set>','#include <set>\n#include "identity.h"'),
        ('base[]="vda"','base[]="mmcblk0"'),('separator[]=""','separator[]="p"'),
        ('expectedMajor=0','expectedMajor=179'),
        ('    if(access("/sys/block/mmcblk0",F_OK)==0 || !attribute(root+"/queue/logical_block_size","512"))return false;',
        '''    std::string model,cmdline;
    if(access("/sys/block/vda",F_OK)==0||!attribute(root+"/queue/logical_block_size","512")||
       !android::base::ReadFileToString("/proc/device-tree/model",&model)||
       !android::base::ReadFileToString("/proc/cmdline",&cmdline)||
       !ctc_gate::board(model,cmdline))return false;''')):
        gs=edit(gs,old,new)
    guard.write_text(gs)
    for old,new in (('// ARMv7 guest only. This branch refuses a physical eMMC and requires exactly\n// the fully labelled 4 GiB blank virtio fixture made by outer.py.',
            '// Offline SM-G5309W ARM32 board trial. Enforce the complete geometry and firmware identity.'),
        ('"/dev/block/vda27"','"/dev/block/mmcblk0p27"'),
        ('CTC12-ARM32-VM-1','CTC12-ARM32-CTC-G5309W-HW1-SESSION-1'),
        ('CTC_TRIAL prepare guest','CTC_TRIAL prepare board'),
        ('tests.get(),"ctc12"','tests.get(),"ctc12g5309w"'),
        ('size!=5823774720ULL || access("/sys/block/mmcblk0",F_OK)==0',
           'size!=5823774720ULL || major(s.st_rdev)!=179 || minor(s.st_rdev)!=27'),
        ('''b[56]!=0x53 || b[57]!=0xef ||
       b[58]!=1 || b[59]!=0 || (b[96]&4)!=0 || memcmp(&b[120],"ctc12host",10)!=0''','!ctc_gate::clean(b,sizeof(b))'),
        ('    if(mount(outer,root,"ext4",safe|MS_REMOUNT,"barrier=1"))',
         '''    struct statfs64 prior{};
    if(fstatfs64(dir.get(),&prior)||uint64_t(prior.f_bavail)*prior.f_bsize<512ULL*1024*1024)
        return stop("reserve");
    if(mount(outer,root,"ext4",safe|MS_REMOUNT,"barrier=1"))''')):
        trial=edit(trial,old,new)
    return trial

