#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild a plain Linux kernel in a new directory. Never connects to a device.
board: physical SoC code, verification only.  virt: baseline, media: isolated emulator with ION.
"""
from pathlib import Path
import sys,os,shutil,hashlib,json,subprocess as sp,re
patches={'mmap-abi.diff':'2610109de905ff2285178393787fc307bfe89bb9e1c1b125abcd6c8e3f220fd8',
'abi-calls.diff':'36a56f603e6611b09bbc0971ff27ce8a5fdf8f4c659aa7281464773992d9a816',
'binder-context.diff':'9a230f6744baf44b2c5fd8e7d878c99f5de28baba4b935e6ef62436ecf2fe5f4',
'clock-abi.diff':'1643189185bda8c78740a529725754a4e802c91e48ea603873efceaf1b591c7d',
'time64-compat.diff':'878e9c222d7fad3a8401edd6983890386daae7ae63d8d0f7eaa9775365ec5312'}
kitfiles={'IO1/compile.sh':'44f017904cdcf1b0e568d3447296b13d765d85e263b81c9d5728444b31d4ed16',
'IO1/edits.json':'65a14c3800652dbfbc18b2dcfe4b5e85324c5eb56c747c4c72cc5155d890e9d0',
'IO1/io1.patch':'a934896bc99b3da95b22e0605c8bb242211ffbd22fbbf7b7aaee99ba8b6a5c07',
'slot_lab/slot_kernel.py':'fd76b8db159b8315978d29edb4c6d4d7901fac2a6bfedc1509c8dbee3de08e86',
'slot_lab/ctc_slot.c':'623ec4de73dd74aacc1ebf9bff0ee3a8da06d079cdf6a37f5f907aa8ce2b7611'}
virtextra={'virt-display.diff':'70671cf42ccfc6a20d17e5e117aff240733cde44cd2b8548c9aab0faf723e2c6'}
def check(v,msg):
    if not v: raise ValueError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def expect(f,h):
    check(f.is_file() and not f.is_symlink() and sha(f)==h,str(f))
def once(s,a,b):
    check(s.count(a)==1,a)
    return s.replace(a,b)
def config(p):
    return dict(re.findall(r'^CONFIG_(\w+)=(.+)$',p.read_text(),re.M))
def main(mode,archive,delta,d):
    check(mode in ['board','virt','media'] and os.getuid()!=0 and d.is_absolute() and d.resolve()==d
          and ' ' not in str(d) and d.parent.is_dir() and not d.exists() and not d.is_symlink(),'fresh absolute path in Linux')
    ref=archive/'Native64-Rev11/Kernel'
    src=archive/'Native64-IO2/Source'
    expect(ref/'inputs.sha256','03a171d714198c841807cefcdc680a29a4df3258cd3fcaeff6ba3d7e7aadce20')
    extra=dict(patches)
    if mode!='board':extra.update(virtextra)
    if mode=='media':extra['virt-ion.diff']='8dff027c3c1957ec29b7e525a130fa50ae6cbd678cbf8e0e39e9417c71181a70'
    for k,v in extra.items():expect(delta/k,v)
    for k,v in kitfiles.items():expect(src/k,v)
    d.mkdir(mode=0o700)
    stage=d/'recipe';stage.mkdir()
    for k in extra:shutil.copyfile(delta/k,stage/k)
    for k in kitfiles:shutil.copyfile(src/k,stage/Path(k).name)
    script=(stage/'compile.sh').read_text()
    opening=script.index('patch --quiet --forward --binary --batch --fuzz=0 -p1 -d tree < "$extra/io1.patch"')
    closing=script.index('for t in "$tc"/aarch64-linux-androidkernel-*; do')
    installs=''
    if mode=='board':
        installs=script[opening:closing]+'python3 -IB "$extra/slot_kernel.py" apply tree\n'
        config_cmd='''cp "$src/rev11.config" out/.config
bash tree/scripts/config --file out/.config -d FB_VIRTUAL -e NETFILTER_XT_MATCH_POLICY -e EXT4_FS_POSIX_ACL -e TMPFS_POSIX_ACL
'''
    else:
        f=delta/('ion.config' if mode=='media' else 'virt.config')
        expect(f,'a39425d1e6ae0350a6b03f2c8fa47387db60c986569a225047acdbba466434fd' if mode=='media'
              else '8757de5ba1a7d057131667f45f7f6af8bfc3e79a1896baf04601d8399b7720fb')
        shutil.copyfile(f,stage/'virt.config')
        config_cmd='cp "$extra/virt.config" out/.config\n'
    for p in extra:
        installs+='patch --batch --binary --forward --fuzz=0 -p1 -d tree < "$extra/'+p+'"\n'
    script=script[:opening]+installs+script[closing:]
    script=once(script,'cp "$src/rev11.config" out/.config\n',config_cmd)
    version='io3' if mode=='board' else 'virt'
    script=once(script,'LOCALVERSION=-ctc64-rev11-io1','LOCALVERSION=-ctc64-rev11-'+version)
    if mode=='board':
        script=once(script,'cmp "$src/rev11.config" .config','''grep -Fxq 'CONFIG_CTC_DT_SIMSLOT=y' .config
grep -Fxq '# CONFIG_CHECK_SIMSLOT_COUNT is not set' .config''')
    else:
        start=script.index('cmp "$src/rev11.config" .config')
        stop=script.index('nice -n 10 make',start)
        script=script[:start]+'cmp "$extra/virt.config" .config\n'+script[stop:]
    script=once(script,'sha256sum -c "$extra/io1.sha256"','test -s arch/arm64/boot/Image.gz')
    script=once(script,'nice -n 10 make','nice -n 14 make')
    (stage/'compile.sh').write_text(script)
    sp.run(['bash',stage/'compile.sh',d/'build',ref],check=True)
    out=d/'build/out'
    c=config(out/'.config')
    prev=config(ref/'rev11.config') if mode=='board' else config(stage/'virt.config')
    diff={n:[prev.get(n),c.get(n)] for n in sorted(set(c)|set(prev)) if c.get(n)!=prev.get(n)}
    required='ARM64 COMPAT SECCOMP_FILTER SECURITY_SELINUX ANDROID_BINDER_IPC EXT4_FS_POSIX_ACL TMPFS_POSIX_ACL FS_POSIX_ACL NETFILTER_XT_MATCH_POLICY ANDROID_PARANOID_NETWORK NETFILTER_XT_MATCH_QTAGUID BLK_DEV_DM ASHMEM ZRAM'
    for sym in required.split():check(c.get(sym)=='y',sym)
    check(c.get('ARCH_MMAP_RND_BITS')=='24' and c.get('ARCH_MMAP_RND_COMPAT_BITS')=='16','randomization')
    if mode=='board':
        check(all(c.get(k)=='y' for k in ['ARCH_MSM','ARCH_MSM8916','MACH_FORTUNA_CTC','CTC_DT_SIMSLOT','HW_RANDOM_MSM','ION',
                                        'FB_MSM_MDSS','FB_MSM_MIPI_HX8389C_QHD_VIDEO_PANEL','FB_MSM_MDSS_WRITEBACK']),'board')
        check(not any(c.get(k)=='y' for k in ['ARCH_VEXPRESS','FB_VIRTUAL','VIRTIO_BLK','HW_RANDOM_VIRTIO']),'not a virtual build')
        check(set(diff)<={'CTC_DT_SIMSLOT','NETFILTER_XT_MATCH_POLICY','EXT4_FS_POSIX_ACL','TMPFS_POSIX_ACL','FS_POSIX_ACL',
                          'HAVE_ARCH_MMAP_RND_BITS','HAVE_ARCH_MMAP_RND_COMPAT_BITS','ARCH_MMAP_RND_BITS_MIN','ARCH_MMAP_RND_BITS_MAX',
                          'ARCH_MMAP_RND_BITS_DEFAULT','ARCH_MMAP_RND_BITS','ARCH_MMAP_RND_COMPAT_BITS_MIN','ARCH_MMAP_RND_COMPAT_BITS_MAX',
                          'ARCH_MMAP_RND_COMPAT_BITS','GENERIC_ACL','FB_VIRTUAL',
                          'FB_SYS_FILLRECT','FB_SYS_COPYAREA','FB_SYS_IMAGEBLIT','FB_SYS_FOPS'},diff)
    else:
        check(not diff and c.get('ARCH_VEXPRESS')=='y' and not c.get('ARCH_MSM'),'virt')
        if mode=='media':check(c.get('ION')=='y' and c.get('DMA_SHARED_BUFFER')=='y' and not c.get('ION_MSM'),'system ION')
    symbols=(out/'System.map').read_text()
    needed=['sys_clock_gettime','sys_clock_getres','sys_getrandom','sys_memfd_create','sys_seccomp','linux_arm32_domain_init',
            'sys_call_table','compat_sys_call_table','binder_transaction','ext4_set_acl']
    if mode=='board':needed+=['ctc_slot_probe']
    if mode=='media':needed+=['ctc_ion_init','ion_device_create','ion_system_heap_create']
    for sym in needed:check(re.search(' '+sym+r'(\.\S+)?$',symbols,re.M),sym)
    sums={n:sha(out/n) for n in ['.config','vmlinux','arch/arm64/boot/Image','arch/arm64/boot/Image.gz']}
    report=dict(version=version,delta=extra,inputs=kitfiles,build=sums,config=diff,symbols=needed)
    result=d/'build.json'
    result.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    if (delta/(mode+'.json')).is_file():check((delta/(mode+'.json')).read_bytes()==result.read_bytes(),'rebuild mismatch')
    print('PASS',mode,sums['arch/arm64/boot/Image.gz'])
if __name__=='__main__':
    main(sys.argv[1],*[Path(p).absolute() for p in sys.argv[2:]])

