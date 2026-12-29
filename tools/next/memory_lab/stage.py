#!/usr/bin/env python3
"""Prepare single-purpose offline ARM64 guests for an Android 12L compressed-memory comparison."""
import sys,hashlib,os,subprocess as sp,json,shutil,tempfile
from pathlib import Path
from raw_ext4 import Ext4
from run_android_lab import check,sha
digest=lambda b:hashlib.sha256(b).hexdigest()
reference='62f72bf1272da46abc11d23c85ac09661e6b92fd7d2d07a4475300cb6be912c4'
ui='f5f9bec9090581b21ad49ed415d5ea3f0f8755db46ba4fd6e1ae0c74b627c430'
rc='/system/vendor/etc/init/hw/init.ctcvirt.rc'
tab='/system/vendor/etc/fstab.ctcvirt'
post='/system/etc/ctc-postboot.sh'
def change(d,p,before,new):
    check(digest(d.read(p))==before,p)
    d.replace(p,new)
    check(d.read(p)==new,p)
def contexts(d):
    """Follow the product-specific zram0 mapping in Android's reference virtual products."""
    lab=Path(os.environ['LAB'])
    base=lab/'a53-product/out'
    policy=base/'target/product/ctcvirt64/system/vendor/etc/selinux/precompiled_sepolicy'
    file='/system/vendor/etc/selinux/vendor_file_contexts'
    current=d.read(file)
    check(digest(d.read('/system/vendor/etc/selinux/precompiled_sepolicy'))==sha(policy),'virtual device policy')
    for sub in ['generic/goldfish/sepolicy/common','google/cuttlefish/shared/sepolicy/vendor']:
        source=lab/'los19/device'/sub/'file_contexts'
        check(['/dev/block/zram0','u:object_r:swap_block_device:s0'] in [r.split() for r in source.read_text().splitlines()],sub)
    check(b'/dev/block/zram' not in current and current.endswith(b'\n'),'no duplicate rule')
    changed=current+b'/dev/block/zram0    u:object_r:swap_block_device:s0\n'
    with tempfile.TemporaryDirectory() as tmp:
        context=Path(tmp)/'vendor_file_contexts'
        context.write_bytes(changed)
        sp.run([base/'host/linux-x86/bin/checkfc',policy,context],check=True)
    change(d,file,'b238d71b40a72f5dc2d35da0fc24d775cfc6933f68878ce5e127dc838acbc745',changed)
def settings(d,size,modern=True,typed=True):
    check(size in (256,384,512),'size')
    # This Android 12L fs_mgr opens max_comp_streams for all non-negative
    # values (including the default 0). Linux 6.18 no longer exports it.
    data=d.read(tab).rstrip()+b'\n/dev/block/zram0 none swap defaults zramsize='+str(size*1024*1024).encode()
    data+=(b',max_comp_streams=-1' if modern else b'')+b'\n'
    init=d.read(rc).rstrip()+b'\n\non post-fs-data\n    swapon_all /vendor/etc/fstab.ctcvirt\n'
    change(d,tab,'f58b79ecf662b3e27a886cb1574abe08d708e3a9855a6355c555eb9a8dfb795c',data)
    change(d,rc,'a2e61f4f46122a9c270206f3703b5f9d35b2dde6efa1e5b89190bae7e47bb7c2',init)
    if typed:contexts(d)
measure=r'''
memory_status() {
    {
        echo "sample=$1"
        cat /proc/uptime
        grep -E '^(MemTotal|MemFree|MemAvailable|Cached|Active|Inactive|Active\(anon\)|Inactive\(anon\)|AnonPages|SwapTotal|SwapFree|SwapCached|Slab|Shmem|Dirty|Zram):' /proc/meminfo
        grep -E '^(pswpin|pswpout|pgmajfault|oom_kill|workingset_refault_file|allocstall_dma|pgscan_kswapd|pgscan_direct) ' /proc/vmstat || true
        cat /proc/pressure/memory || true
        echo end
    } >>memory.txt 2>/dev/null
    return 0
}
memory_status boot
'''
def replace(b,old,new):
    check(b.count(old)==1,old)
    return b.replace(old,new)
def test_hooks(d):
    data=d.read(post).decode()
    for key in ['[ "$(getprop ro.product.device)" = ctcvirt64 ]','CTCLAB','CTC_LAB_CODEC_PROBE']:
        check(key in data,key)
    data=replace(data,'echo CTC_LAB_PROBE_STARTED\n','echo CTC_LAB_PROBE_STARTED\n'+measure)
    data=replace(data,'echo CTC_LAB_CODEC_PROBE\n','memory_status ready\necho CTC_LAB_CODEC_PROBE\n')
    data=replace(data,'    for abi in arm64-v8a armeabi-v7a; do','    memory_status installed\n    for abi in arm64-v8a armeabi-v7a; do')
    data=replace(data,'        echo "DONE $abi"','        memory_status "$abi"\n        echo "DONE $abi"')
    data=replace(data,'echo "CTC_LAB_CODEC_RESULT=$?"',r'''echo "CTC_LAB_CODEC_RESULT=$?"
(
    cat /proc/swaps
    dumpsys meminfo --oom | grep -E '^ *(Total RAM:|Free RAM:|Used RAM:|Lost RAM:|ZRAM:|Tuning:)'
) >>memory.txt 2>/dev/null || true
memory_status end''')
    sp.run(['bash','-n'],input=data.encode(),check=True)
    change(d,post,'c9a7106201bf9dcdb7bfd828cdcff5cf343e0e0221137ab1e27c5de6e48765d0',data.encode())
def main(src,dest,size,build,modern=True,typed=True):
    check(os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'fresh Linux working folder')
    check(sha(src/'guest.json')==reference,'supported media guest only')
    rec=json.loads((src/'guest.json').read_bytes())
    check(rec['arch']=='arm64' and rec['source']=='a53' and rec['sdk']==32,'virtual only')
    check(size in (0,256,384,512),'compression profile')
    dest.mkdir()
    disk=dest/'demo';disk.mkdir()
    for f,h in rec['sha256'].items():
        check(sha(src/f)==h,f)
        if f=='Image.gz' and build is not None:
            cfg=(build/'.config').read_text().splitlines()
            check(all(t in cfg for t in ['CONFIG_LOCALVERSION="-ctc-a53-guest"','CONFIG_ZRAM_DEF_COMP="lz4"','CONFIG_ZRAM=y','# CONFIG_ZRAM_WRITEBACK is not set']),'virtual zram kernel')
            hashes={k:h for h,k in (x.split() for x in (build/'hashes.txt').read_text().splitlines())}
            for k,h in hashes.items():check(sha(build/k)==h,k)
            shutil.copyfile(build/'arch/arm64/boot/Image.gz',disk/f)
        else:
            sp.run(['cp','--sparse=always','--reflink=auto',src/f,disk/f],check=True)
            check(sha(disk/f)==h,f)
    p=disk/'system.ext4'
    d=Ext4(p,readonly=False)
    if size:
        check(build is not None,'requires compression support')
        settings(d,size,modern,typed)
    test_hooks(d)
    sp.run(['e2fsck','-fn',p],stdout=sp.DEVNULL,check=True)
    runner=disk/'run_android_lab.py'
    text=replace(runner.read_text(),"names=['codec.txt'","names=['memory.txt','codec.txt'")
    compile(text,'virtual-run','exec')
    runner.write_text(text)
    rec['source_system']=rec['guest_system']
    rec['guest_system']=sha(p)
    rec['sha256']={f.name:sha(f) for f in sorted(disk.iterdir())}
    (disk/'guest.json').write_text(json.dumps(rec,indent=2,sort_keys=True)+'\n')
    (dest/'setup.json').write_text(json.dumps(dict(zram_mib=size,edits=d.edits,guest=sha(disk/'guest.json'),image=sha(disk/'Image.gz')),sort_keys=True,indent=2)+'\n')
    print('PASS virtual kit',size,sha(disk/'guest.json'))
if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]),Path(sys.argv[4]) if len(sys.argv)>=5 else None,'--legacy' not in sys.argv,'--untyped' not in sys.argv)
