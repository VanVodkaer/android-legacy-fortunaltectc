"""Read-only audit for non-Treble ARM32 system-as-root images.

This is an ELF availability test, not an emulation of linker namespaces, runtime
dlopen requests or symbol visibility imposed by the Android framework.
No vendor library is executed on the host. Reads the shim map from the linker.
"""
import argparse, hashlib, json, os, re, subprocess, tempfile, posixpath
from functools import lru_cache
from pathlib import Path
from raw_ext4 import Ext4
from bootimage import require,sha256
roots=[
 'bin/mm-qcamera-daemon', 'lib/hw/camera.msm8916.so','lib/hw/camera.vendor.msm8916.so',
 'lib/hw/sensors.msm8916.so','lib/hw/sensors.vendor.msm8916.so',
 'lib/hw/nfc_nci.msm8916.so','lib/hw/gralloc.msm8916.so','lib/hw/hwcomposer.msm8916.so',
 'lib/hw/audio.primary.msm8916.so','lib/libsec-ril.so','lib/libsec-ril-dsds.so',
 'lib/libmmjpeg_interface.so','lib/libqomx_jpegenc.so']
def digest(p):
    with p.open('rb') as inf:
        return hashlib.file_digest(inf,'sha256').hexdigest()
class Audit:
    def __init__(self,img,tmp):
        self.im=im=Ext4(img)
        self.tmp=Path(tmp)
        self.dirs=['/system/vendor/lib','/system/lib','/system/system_ext/lib','/system/product/lib']
        self.apex={}
        for base in ['/system/apex','/system/system_ext/apex']:
            if not im.exists(base):continue
            for d,(mode,*_) in im.ls(base).items():
                if not mode.lstrip('0').startswith('4') or '@' in d:continue
                self.apex[d.removesuffix('.release').removesuffix('.debug')]=base+'/'+d
        for d in sorted(self.apex,key=lambda s:(s not in ['com.android.runtime','com.android.art'],s)):
            p=self.apex[d]+'/lib'
            if im.exists(p):
                if im.exists(p+'/bionic'):self.dirs.append(p+'/bionic')
                self.dirs.append(p)
        self.dirs=[d for d in self.dirs if im.exists(d)]
        self.linker=self.resolve('/system/bin/linker')
        if not self.linker:self.linker=self.resolve('/apex/com.android.runtime/bin/linker')
        require(self.linker,'missing bionic linker')
        b=im.read(self.linker)
        require(b.startswith(b'\x7fELF\x01'),'not ARM32 linker')
        self.shims={}
        for name,dep in re.findall(rb'(/(?:system/)?vendor/[\w.+/-]+\.so)\|([\w.+-]+\.so)',b):
            self.shims.setdefault(self.norm(name.decode()),[]).append(dep.decode())
    def norm(self,name):
        name=posixpath.normpath(name)
        for base in ['vendor','system_ext','product']:
            if name.startswith('/'+base+'/'):return '/system'+name
        if name.startswith('/apex/'):
            a=name.split('/',3)
            if len(a)==4 and a[2] in self.apex:return self.apex[a[2]]+'/'+a[3]
        return name
    @lru_cache(None)
    def resolve(self,p):
        im=self.im
        for _ in range(10):
            p=self.norm(p)
            if not p.startswith('/system/') or not im.exists(p):return None
            d,f=posixpath.split(p)
            mode=im.ls(d)[f][0]
            if mode.startswith('10'):return p
            if not mode.startswith('12'):return None
            link=im.cmd('stat '+p).decode()
            m=re.search(r'Fast link dest: "([^"]+)"',link)
            dest=m[1] if m else im.read(p).decode().rstrip('\0')
            p=posixpath.join(d,dest)
        raise ValueError('cyclic link '+p)
    @lru_cache(None)
    def lookup(self,name):
        if '/' in name:return self.resolve(name)
        for d in self.dirs:
            found=self.resolve(d+'/'+name)
            if found:return found
        return None
    @lru_cache(None)
    def elf(self,p):
        data=self.im.read(p)
        require(data[:6]==b'\x7fELF\x01\x01' and data[18:20]==b'\x28\x00','not ARM32 ELF '+p)
        dest=self.tmp/'asset'
        dest.write_bytes(data)
        text=subprocess.check_output(['readelf','-W','-d','--dyn-syms','-V',dest],text=True,errors='replace')
        needed=re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',text)
        exports,imports,unversioned=set(),set(),set()
        definitions=set(re.findall(r'Index:\s*\d+\s+Cnt:\s*\d+\s+Name:\s*(\S+)',text))
        for l in text.splitlines():
            v=l.replace('<OS specific>: 10','IFUNC').split()
            if len(v)<8 or not v[0].endswith(':') or v[4] not in ('GLOBAL','WEAK','UNIQUE'):continue
            n=v[7].replace('@@','@')
            if v[6]!='UND' and v[5] in {'DEFAULT','PROTECTED'}:
                exports.add(n)
                if '@@' in v[7]:exports.add(n.split('@')[0])
                if '@' not in n:unversioned.add(n)
            if v[6]=='UND' and v[4]=='GLOBAL':imports.add(n)
        return needed,exports,imports,sha256(data),unversioned,definitions
    def audit(self,name):
        entry=self.resolve(name)
        if not entry:return {'error':'file absent'}
        pending=[entry]
        known=set()
        missing=set()
        exports=set()
        requires={}
        providers={}
        while pending:
            p=pending.pop()
            if p in known:continue
            known.add(p)
            deps,e,i,h,glob,defs=self.elf(p)
            for sym in glob:providers.setdefault(sym,[]).append((p,defs))
            requires[p]=i
            exports.update(e)
            for dep in list(deps)+self.shims.get(p,[]):
                loc=self.lookup(dep)
                # The proprietary Adreno layer loads its EGL driver first. In
                # this static inventory only use siblings for that driver's tree.
                egl='/system/vendor/lib/egl/'
                if not loc and p.startswith(egl) and '/' not in dep:
                    loc=self.resolve(egl+dep)
                if loc:pending.append(loc)
                else:missing.add(dep)
        # libdl dispatches a private set of symbols exported by the dynamic linker.
        exports.update(self.elf(self.linker)[1])
        unseen={p:sorted(items-exports) for p,items in requires.items() if items-exports}
        # bionic/linker/linker.cpp find_verdef_version_index and
        # linker_soinfo.cpp check_symbol_version: kVersymGlobal is a valid
        # match for an absent version name in an otherwise unversioned DSO.
        fallback={}
        for p,items in unseen.items():
            for n in items.copy():
                base,sep,version=n.partition('@')
                if not sep:continue
                for provider,defs in providers.get(base,[]):
                    if version not in defs:
                        fallback.setdefault(p,{})[n]=provider
                        items.remove(n)
                        break
        alien={p:sorted(n for n in items if n.split('@')[0] not in exports) for p,items in unseen.items()}
        deps,e,i,h,*_=self.elf(entry)
        return {'sha256':h,'direct_needed':deps,'import_count':len(i),'objects':len(known),
          'missing_files':sorted(missing),'missing_symbols':{p:v for p,v in alien.items() if v},
          'version_review':{p:sorted(set(v)-set(alien[p])) for p,v in unseen.items() if set(v)-set(alien[p])},
          'global_version_matches':fallback,'closure':sorted(known)}
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('image',type=Path)
    parser.add_argument('report',type=Path)
    parser.add_argument('--more',nargs='*',default=[])
    parser.add_argument('--vendor-services',action='store_true',help='Add the installed vendor executables, HAL and EGL modules')
    args=parser.parse_args()
    require(not args.image.is_symlink() and args.image.is_file(),'regular input image only')
    require(args.report.suffix=='.json' and not args.report.is_symlink(),'choose a separate report')
    with tempfile.TemporaryDirectory() as tmp:
        a=Audit(args.image,tmp)
        print('linker',a.linker,'shim entries',len(a.shims),'APEX roots',len(a.apex))
        info={'image_sha256':digest(args.image),'linker':a.linker,'shims':a.shims,'objects':{}}
        bad=0
        entries=['/system/vendor/'+n for n in roots]+args.more
        if args.vendor_services:
            for sub in ('bin','bin/hw','lib/hw','lib/egl','lib/soundfx'):
                directory='/system/vendor/'+sub
                if not a.im.exists(directory):continue
                for name,(mode,*_) in sorted(a.im.ls(directory).items()):
                    if not mode.lstrip('0').startswith('10'):continue
                    f=directory+'/'+name
                    if a.im.read(f)[:4]==b'\x7fELF':entries.append(f)
            entries.append('/system/vendor/lib/libwcnss_qmi.so')
        for p in dict.fromkeys(entries):
            item=a.audit(p)
            info['objects'][p]=item
            if 'error' in item or any(item.get(k) for k in ('missing_files','missing_symbols','version_review')):
                print('review',p,item.get('error',''),item.get('missing_files'),str(item.get('missing_symbols'))[:140],str(item.get('version_review'))[:108])
                bad+=1
        info['review_count']=bad
        print('entry points',len(info['objects']),'readelf unique objects',a.elf.cache_info().misses,'review',bad)
        args.report.write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
        return 1 if bad else 0
if __name__=='__main__':raise SystemExit(main())

