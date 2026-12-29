# SPDX-License-Identifier: GPL-2.0-only
"""Offline ARMv7 Linux 3.10 kernel build. Uses original R2 scripts and the published R11.2 tarball."""
from pathlib import Path
import hashlib,sys,os,shutil,subprocess as sp,tempfile,struct,json,re,zlib,lzma
from delta import check,sha,change
patches={'vfs32.diff':'14b7be09f254b5d6c2c71c9dd60f01ed916f8e00bee19946defe2ecc8dec9aba',
'notify32.diff':'f3a1e081eeeb3836437891831889dab9ce2eadb4277a2e3ee177ad6836898c0b'}
parent={'SM-G5309W-R11.2-source.tar.gz':'b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355',
        'build_v32.sh':'05a4ad56abe368d5b285b7b6154e4d179a063202a47c77f74c8d096a07b4fb6a',
        'virtual/arm32-virt.patch':'0e6cd98a9dc006b37e405433d766b4fe0b26d9e8f42e4659dfdebffcde5d37e9',
        'virtual/config.virt':'d9476a3f5194e1d4378ea2d7a167578518a6fe5bf8c02cd28e714c8c6dd5450c',
        'virtual/arm32-virt.json':'0dd827743efb24e99fd0505f5764ba7f98cb14ef3f264412cbca06d0aee84506'}
r2={'vidc-priority.patch':'8950cabc547d53bed5559c33fb6f17cfe037ce79c59ecdc8a0ea7fcea4d0f565',
    'compat32.patch':'1c78e979a18e64660c3d8413f7a7f64c5507e93aad8d26c5dee2796ee726e637',
    'binder-context.patch':'c01a148c4ea4cbeceea261c7f245f5515ee3e6265a38f46ef5275bfd60918755',
    'brightness.patch':'d189cc2117ed5a36be004e0104f292774ad77dba3007050023bc595f8a562fae',
    'sid_board.sh':'f3a4c5cf6132ed478dc27b871110d30388064ce5b5a379faa7d63043bf76c7eb'}
def apply(src,patch):
    sp.run(['patch','--binary','--batch','--forward','--fuzz=0','-p1','-i',patch],cwd=src,check=True)
def protocol(build,mode):
    m=(build/'System.map').read_text().splitlines()
    syms={p[2]:int(p[0],16) for row in m if len(p:=row.split())==3}
    k=build/'arch/arm/boot'
    image=(k/'Image').read_bytes()
    z=(k/'zImage').read_bytes()
    check(z[36:40]==bytes.fromhex('18286f01'),'ARM zImage header')
    magic=b'\x1f\x8b\x08' if mode=='virt' else b'\xfd7zXZ\0'
    streams=[]
    for m in re.finditer(re.escape(magic),z):
        # The XZ decompressor contains the six-byte signature in its own code.
        # Require exactly one complete embedded stream and compare it to Image.
        dec=zlib.decompressobj(31) if mode=='virt' else lzma.LZMADecompressor(memlimit=64*1024**2)
        try:raw=dec.decompress(z[m.start():],len(image)+1)
        except (zlib.error,lzma.LZMAError):continue
        if dec.eof:streams.append((m.start(),raw))
    check(len(streams)==1 and streams[0][1]==image,'compressed image')
    pos,raw=streams[0]
    off=syms['sys_call_table']-syms['_text']
    rows=struct.unpack_from('<400I',raw,off)
    mapping={263:'sys_clock_gettime',264:'sys_clock_getres',383:'sys_seccomp',384:'sys_getrandom',
             385:'sys_memfd_create',397:'sys_statx'}
    for n in [*range(386,397),398,399]:mapping[n]='sys_ni_syscall'
    for i,name in mapping.items():check(rows[i]==syms[name],(i,name,hex(rows[i])))
    check(b'BR_ONEWAY_SPAM_SUSPECT\0' in raw and b'BR_TRANSACTION_SEC_CTX\0' in raw,'Binder events')
    # The unchanged 32-bit phone config includes upstream vfb. Only the
    # separate virtual target contains the CTC display test implementation.
    drivers=['mdss_dsi_panel_init','mdss_fb_probe','kgsl_device_platform_probe','adreno_probe',
             'wcnss_wlan_probe','msm_ion_probe','msm_vidc_init','msm_sensor_driver_init']
    check(all((entry in syms)==(mode=='board') for entry in drivers),'MSM8916')
    check('vfb_init' in syms and (b'CTC_VFB ' in raw)==(mode=='virt'),'display')
    return dict(checked=mapping,zoffset=pos,dispatch_offset=off,msm=drivers if mode=='board' else [],test_vfb=mode=='virt')
def build(mode,archive,tool,recipe,out):
    check(mode in ('board','virt') and os.getuid()!=0 and out.resolve()==out and not out.exists() and not out.is_symlink(),'fresh Linux folder')
    b=archive/'baseline/kernel'
    br=archive/'kernel-r2'
    for p,items in ((b,parent),(br,r2),(recipe,patches)):
        for name,h in items.items():check((p/name).resolve()==p/name and sha(p/name)==h,name)
    check(shutil.disk_usage('/dev/shm').free>3072*1024**2,'need 3 GiB of temporary RAM space')
    out.mkdir()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as temp:
        top=Path(temp)
        lab=top/'lab'
        board=mode=='board'
        d=lab/('sid32' if board else 'arm32')
        d.mkdir(parents=True)
        a=b/'SM-G5309W-R11.2-source.tar.gz'
        sp.run(['tar','-xzf',a,'--no-same-owner','-C',top,'kernel28r','board/config','r11.2/overlay'],check=True)
        tree=d/'kernel'
        (top/'kernel28r').rename(tree)
        base=top/'r11.2/overlay'
        changes=[p for p in base.rglob('*') if p.is_file()]
        check(len(changes)==6,'inputs')
        for src in changes:
            dst=tree/src.relative_to(base)
            check(src.resolve()==src and dst.resolve()==dst,'base')
            shutil.copyfile(src,dst)
        check((tool/'ctc/arm-linux-androidkernel-ld').is_file() and (tool/'bin/arm-linux-androideabi-gcc-4.9.x').is_file(),'toolchain')
        (top/'toolchain').symlink_to(tool,target_is_directory=True)
        if board:
            cfg=top/'board/config'
            check(sha(cfg)=='32624315ed1f23e854b90a8e635fbd8b59241f639b5d03fa7964e614cc66ba94','config')
            for name in ('vidc-priority.patch','compat32.patch','binder-context.patch'):apply(tree,br/name)
            for n,row in json.loads((br/'binder-context.json').read_bytes())['source'].items():
                check((tree/n).resolve()==tree/n and sha(tree/n)==row['after'],'board binder')
            panel=Path('drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c')
            original=top/'kernel11b'/panel
            original.parent.mkdir(parents=True)
            shutil.copyfile(tree/panel,original)
            shutil.copyfile(br/'brightness.patch',d/'brightness.patch')
            # Already applied and verified the R2 context changes above.
            script=top/'sid_board.sh'
            text=(br/'sid_board.sh').read_text()
            text=change(text,'    patch --batch --fuzz=0 -p1 -d "$d/kernel" -i "$d/binder-context.patch"',
                        '    test -f "$d/kernel/drivers/staging/android/ctc_async_state.h"')
            script.write_text(text)
        else:
            meta=json.loads((b/'virtual/arm32-virt.json').read_bytes())
            apply(tree,b/'virtual/arm32-virt.patch')
            for n,row in meta['files'].items():check((tree/n).resolve()==tree/n and sha(tree/n)==row['to'],n)
            cfg=d/'config.virt'
            shutil.copyfile(b/'virtual/config.virt',cfg)
            script=b/'build_v32.sh'
        for n in patches:apply(tree,recipe/n)
        e=dict(os.environ,TOP=temp,LAB=str(lab),WORK=temp,FROM_PATCH='1',CTC_INPUT_CONFIG=str(cfg))
        if Path('/usr/share/bison').is_dir():e['BISON_PKGDATADIR']='/usr/share/bison'
        sp.run(['bash',script],env=e,check=True)
        obj=d/'out-fixed'
        check(sha(obj/'.config')==sha(cfg),'config stability')
        products={'zImage':'arch/arm/boot/zImage','Image':'arch/arm/boot/Image','config':'.config',
            'System.map':'System.map','vmlinux':'vmlinux'}
        hashes={n:sha(obj/f) for n,f in products.items()}
        for name in ('config','zImage','Image','System.map'):
            shutil.copyfile(obj/products[name],out/name)
        test=protocol(obj,mode)
        info=dict(target=mode,hashes=hashes,source=parent,r2=r2 if board else {},patches=patches,test=test)
        (out/'build.json').write_text(json.dumps(info,sort_keys=True,indent=2)+'\n')
        ref=recipe/(mode+'-build.json')
        if ref.exists():check(sha(ref)==sha(out/'build.json'),'independent build')
        print('PASS',mode,hashes['zImage'])
if __name__=='__main__':build(sys.argv[1],*(Path(p).absolute() for p in sys.argv[2:]))

