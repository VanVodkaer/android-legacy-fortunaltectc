"""ARM32 regression tests on throwaway regular files. No ADB, boot device or physical disk access."""
from disks import *
import tempfile,sys,re
sys.path.insert(0,str(env('H')))
import slots as s

hw_digest='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6'
trial_digest='a4a25401d01a5385b8339a0adba11aded8a5f4d56cba09988ea45ec1df8d1c27'
extent_digest='3b348af49b6b2ebc1a1c1cd9ba827e357469907f2e3f185b16b0402ec4720060'
def inputs(pair='02'):
    src=env('H')
    for rel,hashval in {
        'slots.py':'2722fca4889b755143b9d18724a722d169e8eab0728c63c63c2ff23cd311d5f5',
        'slot.inc':'1881d1244415279c978c429bcae4672509d47964bf862e3b328ff90b77406699',
        '../update.c':'7f0f9d7d2cef55df841123be79dd9cb718eb6ea6294f187b15ce65600da9e629',
        '../ctc11b/package11.py':'bb2578392636cf706a3cf6ebf3e7adc376fdd43cae3030995b5b6160145becd4',
        '../test_installer.py':'f0867ad528b5e4de86396c45ae3d9880a15ef538b441cff0e8fc82de766ca0d0'}.items():
        check(sha(src/rel)==hashval,rel)
    hw=(env('B')/'slots01/HW1-Install/boot.img').read_bytes()
    trial=(W/('pair'+pair)/'offline-only.bin').read_bytes()
    td,ed={'02':(trial_digest,extent_digest),
        '04':('79de6cef5ce99cadc7fe6824c30505cd17267593b5cdd93c6a127b953b2df054',
              '9876308f9fd4e41d5fcbe85df77de157705f7baa197b41bdbd1051470506a9a7')}[pair]
    extent=trial+hw[len(trial):]
    check(s.sha256(hw)==hw_digest and len(hw)==6512656 and s.sha256(trial)==td and
          s.sha256(extent)==ed and len(hw)-len(trial)==30720,'paired images')
    check(s.sha(s.FB)==s.fb_sha and s.sha(s.SYS)==s.sys_sha,'recovery or system')
    return hw,trial,extent

def package(stage,old,new,back):
    stage.mkdir()
    (stage/'boot.img').write_bytes(new)
    label='Return-to-HW1' if back else 'Lab-only'
    source=s.source(not back).replace('R11.4 Lite / '+('Restore R11.4 Lite' if back else 'HW1 VIDC'),'CTC12 / '+label)
    check('CTC12 / '+label in source,'package name')
    exe=s.pkg.compile_updater(stage,source,s.header(old,new))
    check(b'CTC_FIXTURE' not in exe and b'system.img' not in exe and b'--check-target' in exe,'release')
    pkg=s.pkg.archive(stage,'G5309W-CTC12-'+label+'.zip',exe,False)
    checked=s.checks(stage,pkg,old,new)
    check(checked==20,'regressions')
    rec=dict(package=sha(pkg),updater=s.sha256(exe),bytes=pkg.stat().st_size,checks=checked,
             before=s.sha256(old),after=s.sha256(new),system=s.sys_sha,recovery=s.fb_sha)
    return pkg,rec
def txn(root,forward,backward,hw,trial,extent):
    with tempfile.TemporaryDirectory(dir=root) as td:
        t=s.ts.Lab(td)
        s.fill(t.dev['recovery'],s.FB.read_bytes())
        shutil.copyfile(s.SYS,t.dev['system'])
        boot=t.dev['boot']
        remaining=boot.stat().st_size-len(hw)
        # A nonzero tail, different on each run, catches zero padding or whole-slot writes.
        prior=hw+os.urandom(remaining)
        boot.write_bytes(prior)
        t.remember()
        def run(pkg,label,rc,before,after,write=False):
            s.ts.TOP=pkg.parent
            check(boot.read_bytes()==before,'before '+label)
            t.run(label,rc,arch='arm',exe='install-fixture',argv=['3','1',pkg],writing=write)
            t.unchanged(('boot',) if write else ())
            check(boot.read_bytes()==after,'after '+label)
            t.remember()
        running=trial+prior[len(trial):]
        check(running[:len(hw)]==extent,'extent')
        run(backward,'cannot return from HW1',34,prior,prior)
        run(forward,'HW1 to trial',0,prior,running,True)
        run(forward,'cannot reapply',34,running,running)
        # Corrupt one byte beyond the temporary image but inside the HW1 extent.
        off=len(trial)+15
        damaged=running[:off]+bytes([running[off]^1])+running[off+1:]
        boot.write_bytes(damaged);t.remember()
        run(backward,'mismatched residual suffix',34,damaged,damaged)
        boot.write_bytes(running);t.remember()
        run(backward,'return to exact HW1',0,running,prior,True)
        run(backward,'cannot return twice',34,prior,prior)
        check(boot.read_bytes()==prior and sha(t.dev['system'])==s.sys_sha,'complete round trip')
        return dict(checks=t.count,full_boot_equal=True,boot_bytes=len(prior),trailing_bytes=remaining,
                    preserved_suffix=len(hw)-len(trial),system_unchanged=True)
def main(n):
    check(os.getuid()!=0 and re.fullmatch('[0-9]{2}',n) and shutil.disk_usage('/dev/shm').free>3000*1024**2,'temporary storage')
    out=W/('round'+n);out.mkdir()
    pair={'01':'02','02':'04'}[n]
    hw,trial,extent=inputs(pair)
    with tempfile.TemporaryDirectory(prefix='ctc12-cycle-',dir='/dev/shm') as td:
        root=Path(td)
        back,b=package(root/'return',extent,hw,True)
        fwd,f=package(root/'away',hw,trial,False)
        cycle=txn(root,fwd,back,hw,trial,extent)
        record=dict(to_hw1=b,from_hw1=f,roundtrip=cycle,tests=b['checks']+f['checks']+cycle['checks'],
                    phone=False,temporary_files=True,power_cut_atomic=False)
        check(record['tests']==46,'test count')
        # Retain the old version's rollback only. The second pair remains inside
        # the private lab for the single attended test, not a public release.
        shutil.copyfile(back,out/back.name)
        check(sha(out/back.name)==b['package'],'return artifact')
        if pair=='04':
            shutil.copyfile(fwd,out/fwd.name)
            check(sha(out/fwd.name)==f['package'],'matched candidate')
            for tag,zipfile,proof in (('away',fwd,f),('return',back,b)):
                exe=zipfile.parent/'updater/arm/install-release'
                shutil.copyfile(exe,out/tag)
                check(sha(out/tag)==proof['updater'],'read only preflight binary')
            record['pair']=pair
        (out/'result.json').write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
    print('PASS',record['tests'],'tests, full boot and system unchanged')
if __name__=='__main__':main(sys.argv[1])
