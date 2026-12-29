# SPDX-License-Identifier: Apache-2.0
"""Build C4.3 offline on an authenticated C4.2 system image. No phone I/O."""
from pathlib import Path
import json, os, re, shutil, subprocess as sp, sys, tempfile
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1])]
from driver36 import BP, Ext4, TAB, filehash, mdp, require
from ca43 import WHERE,NOTICE,sha,der,audit,load_dir,TREE
PARENT='fddfe5608774079806f68cf36578cf8ac1258f0d03fb08343b03d03d5c457468'
NETD='/system/bin/netd'
OLD='5aba29dca5a3730274bc9bc6aa112a0fce067677158674ad69249241e6596b55'
NEW='90a2b623a081bb7131eddd5e55eef2ee0accbce4dae76d79de436acc4abaafe7'
LIBC='/system/apex/com.android.runtime/lib/bionic/libc.so'
OVERLAY='/system/product/overlay/TrebuchetOverlay.apk'
CA_RECORD='3c9cda064cbf6bad0e9b17863ea6129f97dfc973ff9bd763c1063d0f68c21647'
FOLDER='u:object_r:system_security_cacerts_file:s0'
FILTER='org.fcitx.fcitx5.android/org.fcitx.fcitx5.android.ui.main.MainActivity'
def elf(work,fs,netd):
    def abi(p):return sp.check_output(['readelf','-W','-h','-d','--dyn-syms',p],text=True)
    with tempfile.TemporaryDirectory(dir=work) as d:
        path=Path(d)/'base'
        path.write_bytes(fs.read(NETD))
        base=abi(path)
        path.write_bytes(fs.read(LIBC))
        require(filehash(path)=='96a7c3c28e96644fcbb910e2900d4bb9efc4ee8aea597c674e6ad8ad54e998fa','Bionic')
        libc=abi(path)
    new=abi(netd)
    needed=lambda z:re.findall(r'\(NEEDED\).*?\[([^]]+)\]',z)
    imports=lambda z:set(re.findall(r'\bUND +(\S+)',z))
    require(needed(base)==needed(new) and len(needed(new))==26,'same dependencies')
    added=imports(new)-imports(base)
    require(added=={'freeifaddrs@LIBC_N','getifaddrs@LIBC_N'} and not imports(base)-imports(new),'netd imports')
    require(all(q.replace('@','@@') in libc for q in added),'matching versioned symbols')
    require(all(k in new for k in ['ELF32','ARM','DYN','BIND_NOW']),'32-bit PIE')
    require(b'Rev11 Wi-Fi: installed directly connected' in netd.read_bytes(),'fallback')
    return dict(needed=len(needed(new)),added=sorted(added),bionic=sha(fs.read(LIBC)),unmodified_reference=OLD)
def keep_header(parent,dst):
    # Never include the primary superblock in a live delta. Require it to match
    # exactly except for debugfs write-accounting on the offline staging copy.
    require(dst.name=='system.img' and dst.is_file() and dst.resolve()==dst and dst!=parent,'offline')
    with parent.open('rb') as src,dst.open('r+b') as f:
        before,after=src.read(4096),f.read(4096)
        off=1024+0x178
        require(before[1080:1082]==bytes.fromhex('53ef') and before[:off]==after[:off] and before[off+8:]==after[off+8:],'block and inode counts unchanged')
        kb=lambda x:int.from_bytes(x[off:off+8],'little')
        require(0<=kb(after)-kb(before)<64*1024,'write counter')
        f.seek(off)
        f.write(before[off:off+8])
        f.seek(0)
        require(f.read(4096)==before,'superblock')
def make(parent,netd,overlay,ca,dest):
    require(os.getuid()!=0 and not dest.exists() and not dest.is_symlink() and dest.resolve()==dest,'fresh directory')
    require(filehash(parent)==PARENT and filehash(netd)==NEW and filehash(overlay)=='2828611f34cc8cd8c87ddfdf745eb86387c48f008ea4d3bce75a4a4e96b8d0d2','known components')
    original=Ext4(parent)
    require(sha(original.read(NETD))==OLD and original.meta(NETD)==('100755','0','2000',b'u:object_r:netd_exec:s0\0'),'original netd')
    require(sha(original.read(OVERLAY))=='5727f1b1444fbdba7be947094b371e5c366d7351b1eb78a674910b1e064f40b6','prior overlay')
    prop=original.read(BP)
    require(sha(prop)=='8e00b55369d521b46b2b005ade6571d35b54e2f3de908e973224b7a345c996d1','properties')
    channel=b'ro.ctc.channel=12L-C4.2\n'
    require(prop.count(channel)==1,'channel')
    cert=lambda k:WHERE+'/'+k
    old={k:original.read(cert(k)) for k in sorted(original.ls(WHERE))}
    new=load_dir(ca)
    notice=audit(old,new)
    require(sha(notice)==CA_RECORD,'CA report')
    ca_id=lambda t:sha('\n'.join(sorted(sha(der(d)) for d in t.values())).encode())
    require(ca_id(old)=='18d758d2a9b937e1a7b1589067a2b5b24adc113f6f2b73ee9962977c5515faa4','measured original store')
    dest.mkdir(mode=0o700)
    proof=elf(dest,original,netd)
    (dest/'roots.json').write_bytes(notice)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    fs=Ext4(dst,False)
    for n,data in [(NETD,netd.read_bytes()),(OVERLAY,overlay.read_bytes()),(BP,prop.replace(channel,b'ro.ctc.channel=12L-C4.3\n'))]:
        fs.replace(n,data)
        require(fs.read(n)==data and fs.meta(n)==original.meta(n),'integrity '+n)
    for k in sorted(old.keys()-new.keys()):
        fs.remove(cert(k))
    template=cert('01419da9.0')
    require(original.meta(template)==('100644','0','0',(FOLDER+'\0').encode()),'CA label')
    for k in sorted(new):
        fs.replace(cert(k),new[k],template=template if k not in old else None)
    require(set(fs.ls(WHERE))==new.keys(),'only approved roots')
    for k in sorted(new):
        require(fs.meta(cert(k))==('100644','0','0',(FOLDER+'\0').encode()) and fs.read(cert(k))==new[k],'readback '+k)
    fs.replace(NOTICE,notice,template='/system/etc/security/otacerts.zip')
    require(fs.meta(NOTICE)==('100644','0','0',b'u:object_r:system_file:s0\0'),'notice label')
    fixed={}
    for n in (mdp.POLICY,TAB,LIBC,'/system/etc/init/vold.rc','/system/etc/init/hw/init.rc','/system/bin/vold',
              '/system/apex/com.android.adbd/bin/adbd','/system/etc/selinux/plat_sepolicy.cil','/system/bin/init',
              '/system/vendor/etc/selinux/vendor_sepolicy.cil','/system/bin/vold_prepare_subdirs','/system/etc/security/otacerts.zip',
              '/system/product/app/Fcitx5/Fcitx5.apk','/system/system_ext/priv-app/TrebuchetQuickStepGo/TrebuchetQuickStepGo.apk',
              '/system/priv-app/SettingsProvider/SettingsProvider.apk'):
        data=original.read(n)
        require(data==fs.read(n),'unchanged '+n)
        fixed[n]=sha(data)
    require(len(fs.edits)==174 and len({v['file'] for v in fs.edits})==174,'all and only planned changes')
    free=lambda obj:int(re.search(rb'Free blocks:\s+(\d+)',obj.cmd('stats'))[1])*4096
    print('space',free(fs),free(original),flush=True)
    require(free(fs)==free(original)>160*2**20,'unchanged storage footprint')
    keep_header(parent,dst)
    sp.run(['e2fsck','-fn',dst],stdout=sp.DEVNULL,check=True)
    r=dict(parent=PARENT,unchanged=fixed,system=filehash(dst),edits=fs.edits,elf=proof,channel='12L-C4.3',
           ca=dict(tree=TREE,old=ca_id(old),new=ca_id(new),report=CA_RECORD,**json.loads(notice)['summary']),
           filter=FILTER,policy=mdp.OLD_POLICY,free_bytes=free(fs),size_bytes=dst.stat().st_size)
    (dest/'driver43.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
    print('OK',r['channel'],r['system'],free(fs),flush=True)
if __name__=='__main__':make(*[Path(v).absolute() for v in sys.argv[1:]])
