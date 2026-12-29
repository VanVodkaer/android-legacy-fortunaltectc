"""Match Android 13 public interfaces to a generic Treble vendor policy in a private VM lab.
Keep all neverallow checks enabled. No system, device or host policy is installed.
"""
from pathlib import Path
import sys,subprocess as sp,os,json,re,hashlib,tempfile,tarfile,shutil
def ok(b,msg):
    if not b:raise ValueError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
tree='ee290c4995d69dce264f062e13711121ed61bb99'
archive='aac2f83b2e16cc299487a65250a421aad56beb1ef8d0bff0a61be8e4a4306a1f'
raw='72f7c3577dbd36ea0c8a97e942ad5ab44442415273535e14d8ffe1a0b01a1b2b'
original_plat='4caf2725dfebfc5c445be5756e8c5a1b2145861e16f38eaf1d3d39aea3d4edf8'
def enforcing(data):
    ok(hashlib.sha256(data).hexdigest()==original_plat,'unknown platform policy')
    rule=b'(typepermissive su)'
    ok(data.count(b'typepermissive')==1 and b'\n'+rule+b'\n' in data,'expected debug policy exception')
    return data.replace(rule,b' '*len(rule))
work=Path(os.environ['F13'])
host=Path(os.environ['X12'])/'bin'
m4=Path(os.environ['SD'])/'prebuilts/build-tools/linux-x86/bin/m4'
def unpack(src):
    f=work/'sepolicy13.tar.gz'
    ok(sha(f)==archive and not f.is_symlink(),'policy sources')
    with tarfile.open(f) as z:
        links={}
        for m in z:
            if not m.name.startswith(('public/','private/','vendor/','reqd_mask/','build/')):continue
            p=src/m.name
            ok(p.resolve().is_relative_to(src) and m.size<16*1024**2,'tree')
            if m.isreg():
                p.parent.mkdir(exist_ok=True,parents=True)
                with p.open('xb') as o:o.write(z.extractfile(m).read())
            if m.issym() and m.name.startswith('reqd_mask/'):links[m.name]=m.linkname
        ok(links=={'reqd_mask/'+s:'../private/'+s for s in ('mls_decl','mls_macros','security_classes','access_vectors')},'mask')
        for n,v in links.items():shutil.copyfile(src/'private'/Path(n).name,src/n)
def get(f,path):
    out=sp.run(['debugfs','-R','cat '+path,f],capture_output=True,check=True)
    ok(not out.stderr.splitlines()[1:],path)
    return out.stdout
def filterout(src,mask,out):
    # Android build/file_utils.py::filter_out, with a hash set for exact whole-line matching.
    skip=set(mask.read_bytes().splitlines(keepends=True))
    out.write_bytes(b''.join(l for l in src.read_bytes().splitlines(keepends=True) if l not in skip))
def one(src,d,profile,extra):
    ok(profile in ('user','userdebug'),'variant')
    def call(args,dest=None):
        with (d/'tools.log').open('ab') as log:
            o=sp.run(args,cwd=src,stdout=sp.PIPE,stderr=log)
            if o.returncode:
                print((d/'tools.log').read_text(errors='replace')[-565:],flush=True)
                raise ValueError('tool '+str(args[0])+' failed')
            if dest:dest.write_bytes(o.stdout)
    order=re.findall(r'"([^"]+)"',(src/'build/soong/policy.go').read_text().split('var policyConfOrder = []string{')[1].split('}')[0])
    ok(len(order)==21 and order[13]=='*.te','input ordering')
    flags={'mls_num_sens':'1','mls_num_cats':'1024','target_arch':'arm64','target_with_asan':'false',
           'target_with_dexpreopt':'true','target_with_native_coverage':'false','target_build_variant':profile,
           'target_full_treble':'true','target_compatible_property':'true','target_treble_sysprop_neverallow':'true',
           'target_enforce_sysprop_owner':'true','target_exclude_build_test':'false',
           'target_requires_insecure_execmem_for_swiftshader':'false','target_enforce_debugfs_restriction':'true','target_recovery':'false'}
    dirs=['public','reqd_mask','vendor']
    if extra:
        ok(extra.is_dir() and not extra.is_symlink(),'overlay')
        p=src/'virt';p.mkdir()
        for f in sorted(extra.iterdir()):
            ok(f.is_file() and not f.is_symlink() and re.fullmatch(r'(?:[a-z0-9_-]+\.te|genfs_contexts)',f.name),'overlay type')
            shutil.copyfile(f,p/f.name)
        dirs+=['virt']
    def build(name,parts):
        inputs=[]
        for pat in order:
            for sub in parts:
                inputs.extend(sorted(str(p.relative_to(src)) for p in (src/sub).glob(pat) if p.is_file()))
        conf=src/(name+'.conf')
        call([m4,'--fatal-warnings',*['-D'+k+'='+v for k,v in flags.items()],'-s',*inputs],conf)
        call([host/'checkpolicy','-C','-M','-c','30','-o',name+'.cil',conf.name])
    build('mask',['reqd_mask'])
    build('pub',dirs[:2])
    build('vendor',dirs)
    pub=src/'api.cil'
    filterout(src/'pub.cil',src/'mask.cil',pub)
    filterout(src/'vendor.cil',src/'mask.cil',src/'remaining.cil')
    vs='33.0'
    obj=d/'plat_pub_versioned.cil'
    for base,out in [(pub,obj),(src/'remaining.cil',src/'versioned.cil')]:
        call([host/'version_policy','-b',pub,'-n',vs,'-t',base,'-o',out])
    target=d/'vendor_sepolicy.cil'
    filterout(src/'versioned.cil',obj,target)
    (d/'plat_sepolicy_vers.txt').write_text(vs+'\n')
    image=work/'google64/system.img'
    ok(image.is_file() and not image.is_symlink() and sha(image)==raw,'official Android 13 system')
    platform=d/'plat_sepolicy.cil';m=d/'33.0.cil'
    platform.write_bytes(enforcing(get(image,'/system/etc/selinux/plat_sepolicy.cil')))
    m.write_bytes(get(image,'/system/etc/selinux/mapping/33.0.cil'))
    print('Compiling split policy',profile,flush=True)
    with (d/'policy.log').open('xb') as err:
        out=sp.run([host/'secilc',platform,'-m','-M','true','-G','-c','30','-o',d/'boot.bin','-f','/dev/null',m,obj,target],
           cwd=src,stderr=err,stdout=err)
    lines=(d/'policy.log').read_text(errors='replace')
    print(out.returncode,lines.count('neverallow check failed'),lines[:218],flush=True)
    ok(out.returncode==0 and 'neverallow check failed' not in lines,'policy merge')
    data=sp.check_output([host/'sepolicy-analyze',d/'boot.bin','permissive'],text=True)
    print('permissive',data.strip()[:102] or 'none')
    ok(not data.strip(),'permissive domain')
    info=dict(flavor=profile,inputs=tree,image=raw,flags=flags,neverallow=True,permissive=[],
              platform=dict(before=original_plat,after=sha(platform),change='remove sole typepermissive su exception for VM'),
              sha256={p.name:sha(p) for p in sorted(d.iterdir())})
    (d/'audit.json').write_text(json.dumps(info,sort_keys=True,indent=2)+'\n')
def main(d,profile,extra=None):
    dest=work/d
    ok(os.getuid()!=0 and not dest.exists() and dest.resolve()==dest and dest.parent==work,'new lab only')
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as t:
        here=Path(t)
        unpack(here)
        one(here,dest,profile,Path(extra).absolute() if extra else None)
if __name__=='__main__':main(*sys.argv[1:])

