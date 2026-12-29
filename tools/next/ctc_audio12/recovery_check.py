"""Private recovery installer validation on disposable Linux files only, no ADB."""
from supervised import *
def paired():
    check(os.getuid()!=0 and D.resolve()==D and D==Path(os.environ['CTC_LEGACY_LAB'])/'boot12_lab/audio-trial02','scratch')
    check(shutil.disk_usage('/dev/shm').free>5000*1024**2 and not (D/'round03').exists(),'free ram')
    check(sha(Path(r.__file__))=='7e5976993210eb4607a562ab87954991afd8a0324e5cb0152875c6444f82e02b','pair tester')
    for rel,expect in {
        'slots.py':'2722fca4889b755143b9d18724a722d169e8eab0728c63c63c2ff23cd311d5f5',
        'slot.inc':'1881d1244415279c978c429bcae4672509d47964bf862e3b328ff90b77406699',
        '../update.c':'7f0f9d7d2cef55df841123be79dd9cb718eb6ea6294f187b15ce65600da9e629',
        '../ctc11b/package11.py':'bb2578392636cf706a3cf6ebf3e7adc376fdd43cae3030995b5b6160145becd4',
        '../test_installer.py':'f0867ad528b5e4de86396c45ae3d9880a15ef538b441cff0e8fc82de766ca0d0'}.items():
        check(sha(env('H')/rel)==expect,rel)
    board=json.loads((D/'board.json').read_text())
    trial=(D/'pair05.bin').read_bytes()
    check(sha(jar())=='60adcb9ae56b89558e8f326b5a10789863736b7a94be32e050ab6b211304484a','full HW1 ZIP')
    with tempfile.TemporaryDirectory(prefix='ctc12r2-',dir='/dev/shm') as td:
        root=Path(td)
        r.s.SYS=root/'system.img'
        r.s.FB=root/'recovery.img'
        with zipfile.ZipFile(jar()) as z:
            hw=z.read('boot.img')
            with z.open('system.img') as f,r.s.SYS.open('xb') as o:shutil.copyfileobj(f,o,2**20)
        with tarfile.open(env('WP')/'SM-G5309W-TWRP-FB1/Packages/SM-G5309W-Rev11-TWRP-3.7.0-FB1.tar.md5') as arc:
            check(arc.getnames()==['recovery.img'],'FB1 archive')
            with arc.extractfile('recovery.img') as f:r.s.FB.write_bytes(f.read())
        extent=trial+hw[len(trial):]
        check(sha(r.s.FB)==r.s.fb_sha and sha(r.s.SYS)==r.s.sys_sha,'reference files')
        check(digest(hw)==r.hw_digest==board['hw1'] and len(hw)==6512656 and len(trial)==6481936 and
              digest(trial)==board['boot']=='69261c9b9398b36e53f2f3f4d642ecc43c6b3eb3f8ddeb7136730788188504fd' and
              digest(extent)==board['trial_extent']=='f8ba8f03695f7d888fcde770cbbea6c730f150e10005ab2161b83097d4140b87','images')
        print('Verifying return path first...',flush=True)
        back,b=r.package(root/'return',extent,hw,True)
        print('Return passed',b['checks'],flush=True)
        fwd,f=r.package(root/'away',hw,trial,False)
        print('Trial passed',f['checks'],flush=True)
        cycle=r.txn(root,fwd,back,hw,trial,extent)
        record=dict(to_hw1=b,from_hw1=f,roundtrip=cycle,tests=b['checks']+f['checks']+cycle['checks'],
                    phone=False,temporary_files=True,power_cut_atomic=False,pair='05')
        check(record['tests']==46 and cycle['full_boot_equal'] and cycle['system_unchanged'],'cycle')
        out=D/'round03'
        out.mkdir()
        for tag,z,proof in (('return',back,b),('away',fwd,f)):
            exe=z.parent/'updater/arm/install-release'
            shutil.copyfile(z,out/z.name)
            shutil.copyfile(exe,out/tag)
            check(sha(out/z.name)==proof['package'] and sha(out/tag)==proof['updater'],'transfer')
        (out/'result.json').write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
    print('Passed',record['tests'],'tests; exact reproduction of original boot and system. Removed test copies.')
if __name__=='__main__':paired()
