#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline check of the Rev11 engineering source, measured ABI and guest. No ADB."""
import sys,os,hashlib,re,json,argparse,subprocess as sp,struct,gzip,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent
ev=base/'Evidence'
src=base/'Kernel'
guest=base/'VirtOnly'
def check(v,what):
    if not v:raise ValueError(what)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def verify_files():
    index=base/'SHA256SUMS.txt'
    verify=set()
    for row in index.read_text('utf8').splitlines():
        s,n=row.split('  ',1)
        p=base/n
        check(p.resolve().is_relative_to(base) and not p.is_symlink() and n not in verify and p.is_file() and sha(p)==s,n)
        verify.add(n)
    check(verify=={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file() and p!=index},'file count')
    print('PASS',len(verify),'files')
def profile(config,desired):
    options=dict(re.findall(r'^CONFIG_(\w+)=(.+)$',config.read_text('utf8'),re.M))
    selected=read(desired)
    for k,v in selected.items():check(options.get(k,'n')==v,k)
    return options,len(selected)
def board_proof():
    sys.path.insert(0,str(base/'Tests/abi_rev11'))
    from board import report,parse
    from phone_board import wanted
    f=(ev/'ctc-rev11.dtb').read_bytes()
    stat=report(f,ev/'hw1.sym',ev/'rev11.sym')
    live=read(ev/'live-board.json')
    ref=read(ev/'board.json')
    check(live['dtb']==h(f)==ref['dtb_sha256'],'DTB')
    check(stat['elf_sha256']==read(ev/'stripped.json')['elf_sha256'],'symbols')
    check(ref['hw1']['dtb_offset']==6356992 and ref['hw1']['sha256']=='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6','boot source')
    for k,v in stat.items():
        if k!='elf_sha256':check(json.loads(json.dumps(v))==ref[k],k)
    check((stat['nodes'],stat['active_compatible'],stat['compiled_arm'],stat['compiled_arm64'],len(stat['lost']))==(893,352,274,275,0),'OF')
    exp=wanted(parse(f))
    check(live['matches']==len(exp)==len(live['records'])==98 and not live['different'],'recorded hardware')
    for key,b in exp.items():
        check(live['records'][key]==dict(image=h(b),live=h(b)),key)
    check(live['memory_cells']==[0,0x80000000,0,0x20000000,0,0xa0000000,0,0x20000000],'memory')
    print('PASS Rev11 DTB, 98 recorded properties, 274/274 previous OF matches retained')
def verify_runs(data,api=None,bits=None):
    for n in (32,64):
        for line in [f'NATIVE word={n} binder=8 ok=1',
                     f'FILTER word={n} getpid=allowed getppid=EPERM PASS',
                     f'BINDER_PAIR client={n} service={96-n} transactions=128 bytes=261390 PASS']:
            check(line in data,line)
    for line in ['GUEST 3.10.28-ctc64-rev11-lab aarch64 cpus=4','ZRAM synthetic_pages=512 bytes=2097152 PASS',
                 'LEGACY_NET loopback=ok tag=ok untag=ok stats_header=ok owner=ipv4,ipv6 quota2=ipv4,ipv6','RESULT PASS']:
        check(line in data,line)
    check('Kernel panic' not in data and 'RESULT FAILURE' not in data,'guest failure')
    if api:
        check(f'ro.system.build.version.sdk={api}' in data and f'bits={bits} result=2096128 PASS' in data,'ART')
        if bits==32:
            check('BIONIC_SUMMARY ok=12 total=12' in data and 'CAMERA_DAEMON_LINKER_LIST failed=0' in data,'HAL')
def replay():
    # This path intentionally has no input option to select a board kernel, disk or hardware.
    with tempfile.TemporaryDirectory() as d:
        img=Path(d)/'Image'
        blob=gzip.decompress((guest/'guest.gz').read_bytes())
        check(h(blob)==read(ev/'build.json')['guest_image'],'guest image')
        img.write_bytes(blob)
        cmd=[sys.executable,'-IB',base/'Tests/qemu_console.py','90','qemu-system-aarch64']
        if os.environ.get('QEMU_SHARE_DIR'):cmd+=['-L',os.environ['QEMU_SHARE_DIR']]
        cmd+=['-nodefaults','-no-user-config','-no-reboot','-nic','none','-display','none','-serial','stdio','-monitor','none',
              '-machine','virt,gic-version=2,highmem=off','-global','virtio-mmio.force-legacy=true',
              '-accel','tcg,thread=multi','-cpu','cortex-a53','-smp','4','-m','1024M',
              '-kernel',img,'-initrd',guest/'initramfs.gz',
              '-append','console=ttyAMA0,115200 earlyprintk=pl011,0x9000000 rdinit=/init panic=2 loglevel=6 ctc_qemu_check=rev11']
        p=sp.run(cmd,cwd=d,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=110)
        text=p.stdout.decode('utf8','replace')
        check(p.returncode==0,text[-450:])
        verify_runs(text)
        print('PASS fresh guest reboot, mixed 32/64 Binder transactions, seccomp and compressed RAM')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--vm',action='store_true',help='Linux only. Replay the generic guest RAM and IPC checks in local QEMU.')
    args=p.parse_args()
    verify_files()
    build=read(ev/'build.json')
    proof=read(src/'source.json')
    check(proof['patch']==sha(src/'rev11-arm64.patch') and len(proof['changed'])==99,'source set')
    for i in ['full_elf','image','gzip','config']:
        check(build['primary'][i]==build['independent'][i],i)
    prof,n=profile(src/'rev11.config',src/'wanted.json')
    g,_=profile(guest/'guest.config',guest/'wanted.json')
    check(n==170 and prof['ARCH_MSM8916']=='y' and g.get('ARCH_MSM')==None and g['ARCH_VEXPRESS']=='y','different platforms')
    for c in [g,prof]:
        for k in ['ARM64','COMPAT','ZRAM','SWAP','ASHMEM','SECCOMP_FILTER','SECURITY_SELINUX','ANDROID_BINDER_IPC']:
            check(c[k]=='y',k)
        check('SECURITY_SELINUX_DEVELOP' not in c and 'ANDROID_BINDER_IPC_32BIT' not in c,'profile')
    data=gzip.decompress((base/'BoardOnly/Rev11-kernel.gz').read_bytes())
    check(h(data)==build['primary']['image'] and build['primary']['image']!=build['guest_image'],'image')
    check(data[56:60]==b'ARM\x64' and struct.unpack_from('<Q',data,8)[0]==0x80000,'ARM64 header')
    check(build['primary']['config']==sha(src/'rev11.config') and build['primary']['gzip']==sha(base/'BoardOnly/Rev11-kernel.gz'),'rebuild')
    print('PASS board AArch64, 170 selected settings, same recorded build digests')
    board_proof()
    abi=read(ev/'abi.json')
    before=read(ev/'abi-before.json')
    check(before['equal']==102 and abi['compared']==abi['equal']==126 and not abi['different'],'ABI')
    check(abi['configs']['64']==sha(src/'rev11.config') and abi['configs']['32']==sha(ev/'hw1.config'),'config links')
    for name,size in [('isp',75776),('mdp',72)]:
        p=ev/(name+'32.vector')
        check(sha(p)==sha(ev/(name+'64.vector'))==abi['vectors'][name]['sha256'] and p.stat().st_size==size,name)
    for d in read(ev/'bus.json')['results']:
        check((d['users'],d['moved'],d['reused'],d['storage'])==(251,5,83,300*d['bits']//8),'bus')
    print('PASS ABI 126/126, camera and display vectors match, bus allocator ILP32/LP64')
    for file,api,bits in [('guest',None,None),('android11-arm',30,32),('android12l-arm',32,32),('android12l-arm64',32,64)]:
        verify_runs((ev/(file+'.log')).read_text('utf8',errors='replace'),api,bits)
    print('PASS recorded tests for two Android 12L user spaces and matching Android 11 user space')
    if args.vm:replay()
    print('Offline result only. No real phone or bootloader was accessed.')
if __name__=='__main__':main()
