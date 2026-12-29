"""Preflight production Qualcomm policy against 12L neverallow rules, away from the active build."""
from pathlib import Path
import os,sys,json,subprocess as sp,re
lab=Path(os.environ['LAB'])
top=lab/'los19'
dest=lab/'policy12'
q='device/qcom/sepolicy-legacy-um/'
los='device/lineage/sepolicy/qcom/'
device='device/samsung/msm8916-common/sepolicy/vendor/'
pub=[q+s for s in ('generic/public','generic/public/attribute','qva/public','qva/public/attribute',
 'generic/product/public','qva/product/public')]
priv=[q+s for s in ('generic/private','qva/private','generic/product/private','qva/product/private')]+[los+'private']
vendor=[q+s for s in ('legacy/vendor/common/sysmonapp','legacy/vendor/ssg','legacy/vendor/common')]+[los+s for s in ('dynamic','vendor','legacy-vendor')]
def safe_change(p,s):
    f=dest/'changes'/p
    f.parent.mkdir(exist_ok=True,parents=True)
    f.write_text(s)
    return str(f)
def edit(p):
    s=Path(p).read_text()
    if p.endswith('/legacy/vendor/common/hal_bootctl.te'):
        s="ifelse(ctc_single_slot, `true', `', `\n"+s+"\n')\n"
    elif p.endswith('/generic/private/qti-testscripts.te'):
        s=s.replace('  permissive qti-testscripts;', "  # Keep this debug domain enforcing in the offline 12L build.")
    elif p in ('system/sepolicy/private/su.te','device/lineage/sepolicy/common/private/backuptool.te'):
        s=re.sub(r'(?m)^( *)permissive (su|backuptool);$',r'\1# Keep the \2 domain enforcing in the offline 12L build.',s)
    elif p==device+'file.te':
        s=''.join(line for line in s.splitlines(True) if not re.match('type (firmware_file|persist_file),',line))
        if 'vendor_sensors_dbg_prop' not in s:
            s+='\n# A single restricted sensor property type for the bundled Qualcomm HAL.\n'
            s+='vendor_restricted_prop(vendor_sensors_dbg_prop)\n'
    if s!=Path(p).read_text():return safe_change(p,s)
    return p
def makeargs(variant='user',slot=1):
    os.chdir(top)
    line=(dest/'selected').read_text().splitlines()[slot]
    words=line.split('"( ')[-1] if '"( ' in line else line.split('"(')[1]
    cmd=words.split(' >')[0].split()
    assert cmd[0].startswith('out/soong/.intermediates/prebuilts/build-tools/m4/') and '-s' in cmd and len(cmd)>120
    args=cmd[:cmd.index('-s')+1]
    args=[('target_build_variant='+variant if w.startswith('target_build_variant=') else w) for w in args]
    files=cmd[len(args):]
    assert all(Path(f).is_file() for f in files),[f for f in files if not Path(f).is_file()][:3]
    files=[edit(f) for f in files]
    official=pub+(priv if slot else [])+vendor
    for basename in ['te_macros','attributes','ioctl_defines','ioctl_macros','*.te','genfs_contexts']:
        found=[]
        for folder in official:
            for p in sorted(Path(folder).glob(basename)):
                found.append(edit(str(p)))
        if basename=='*.te':
            idx=next(i for i,f in enumerate(files) if f.endswith(device+'file.te'))
        else:
            positions=[i for i,f in enumerate(files) if f.endswith('/'+basename)]
            if not positions and not found:continue
            assert positions,basename
            idx=positions[-1]+1
        files[idx:idx]=found
    return args+['-D','ctc_single_slot=true']+files
def run(kind='user',slot=1):
    args=makeargs(kind,slot)
    label=kind+'-'+str(slot)
    f=dest/(label+'.conf')
    env=os.environ.copy()
    env.pop('LD_LIBRARY_PATH',None)
    env['ASAN_OPTIONS']='detect_leaks=0'
    with f.open('wb') as fp:sp.run(args,stdout=fp,check=True,env=env)
    print('Preflight',kind,slot,len(args),'inputs',flush=True)
    cp=['out/host/linux-x86/bin/checkpolicy','-M','-c','30']
    if slot==0:cp+=['-C']
    product=dest/(label+'.bin')
    sp.run(cp+['-o',product,f],check=True,env=env)
    if slot:
        items=sp.check_output(['out/host/linux-x86/bin/sepolicy-analyze',product,'permissive'],env=env,text=True).split()
        assert not items,items
    print('Policy OK',kind,slot)
if __name__=='__main__':run(*([sys.argv[1],int(sys.argv[2])] if len(sys.argv)==3 else []))

