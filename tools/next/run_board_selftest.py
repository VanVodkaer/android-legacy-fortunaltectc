#!/usr/bin/env python3
"""Run prebuilt ARM64 research checks, unprivileged and offline. QEMU only."""
from pathlib import Path
import hashlib,json,os,subprocess as sp,sys,tempfile,gzip
def need(ok,msg):
    if not ok:sys.exit(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    root=Path(__file__).resolve().parent
    need(len(sys.argv) in [1,3],'python3 run_board_selftest.py [arm32|arm64|r11 system.img]')
    need(os.getuid()!=0,'Use an unprivileged user')
    name=sys.argv[1] if len(sys.argv)==3 else 'sensor'
    reg=json.loads((root/'samples.json').read_text())
    need(name in reg,name)
    config=reg[name]
    kd=root/config['kernel']
    rd=root/config['ramdisk']
    need(sha(kd)==config['kernel_sha256'] and sha(rd)==config['ramdisk_sha256'],'file checksum mismatch')
    args=['qemu-system-aarch64']
    if 'QEMU_SHARE_DIR' in os.environ:args+=['-L',os.environ['QEMU_SHARE_DIR']]
    args+=['-nodefaults','-no-user-config','-no-reboot','-nic','none','-display','none','-serial','stdio',
           '-monitor','none','-machine','virt,gic-version=2','-accel','tcg,thread=multi',
           '-cpu','cortex-a53','-smp','4','-m','1024M']
    if name!='sensor':
        img=Path(sys.argv[2]).resolve()
        need(img.is_file() and ',' not in str(img) and img.stat().st_size==config['disk_bytes'] and
             sha(img)==config['disk_sha256'],'Use the exact raw ext4 reference image from the report.')
        args+=['-drive','if=none,id=system,format=raw,readonly=on,file='+str(img),'-device','virtio-blk-device,drive=system']
    with tempfile.TemporaryDirectory() as tmp:
        k=Path(tmp)/'Image'
        k.write_bytes(gzip.decompress(kd.read_bytes()))
        cmdline='console=ttyAMA0 earlycon=pl011,0x09000000 panic=2 rdinit=/init loglevel='+('7' if name=='sensor' else '5')
        args+=['-kernel',str(k),'-initrd',str(rd),'-append',cmdline]
        p=sp.run(args,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=300)
    lines=p.stdout.decode(errors='replace').splitlines()
    markers=['GUEST 6.18.71-ctc-rev11-lab aarch64 cpus=4','NATIVE word=64 binder=8 ok=1',
             'NATIVE word=32 binder=8 ok=1','PANEL_SEQUENCE_OK on=26 off=2 errors=28 brightness=256','RESULT PASS']
    if name=='sensor':
        markers+=['CTC_I2C_MOCK ID=0x41 accepted, ID=0x34 rejected, invalid writes=0',
                  'IIO_K2HH samples=16384,-8192,4096 scales=0.000598 0.001196 0.002392',
                  'IIO_K2HH raw=3 scale=3 rate=100 PASS']
    elif name=='r11':
        markers+=['BIONIC_SUMMARY ok=12 total=12','CAMERA_DAEMON_LINKER_LIST failed=0']
    else:
        bits=name[3:]
        markers+=[f'QUOTA2 arch={bits} ipv4 before=8192 after=8161 diff=31 removed=1',
                  f'QUOTA2 arch={bits} ipv6 before=8192 after=8141 diff=51 removed=1']
        need(any('bits='+bits+' result=2096128 PASS' in s for s in lines),'ART result not found')
    need(p.returncode==0 and not any('Kernel panic' in s for s in lines),'abnormal QEMU termination')
    missing=[m for m in markers if m not in lines]
    need(not missing,repr(missing))
    need(len([s for s in lines if s.startswith('REGISTERED /sys/bus/') and s.endswith('=1')])==3,'driver registration')
    print(name,'passed',len(markers),'required markers, three registered drivers, isolated from physical hardware')
if __name__=='__main__':main()

