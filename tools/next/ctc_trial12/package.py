# SPDX-License-Identifier: Apache-2.0
"""Build an offline recovery ZIP using the tested HW1 partition checks. No ADB."""
import os, sys, json, hashlib, shutil, tempfile, subprocess, zipfile
from pathlib import Path
tools=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(tools),str(tools/'ctc11b')]
if 'CROSSDIR' in os.environ:
    sys.path.append(str(Path(os.environ['CROSSDIR'])/'usr/lib/python3/dist-packages'))
import package11 as pkg, test_installer as tests
from bootimage import require, BOOT, SYSTEM, read_image, FOOT, sha256
from unpack_system import digest
PRODUCTS={
    '255f6e511806fafe634fec4faba05ae4da74288b4af723fa9ff5ed239da6c18b':'C4.4',
    'ce2124fa6615512506538f31e9bb8121ced950290e0bb024abd295c0cc25eb96':'C4.3',
    'fddfe5608774079806f68cf36578cf8ac1258f0d03fb08343b03d03d5c457468':'C4.2',
    '5790377196d63106765e3750e2aec1bdb34a91d5d2d810b93a246d6a3d0ed849':'C4.1',
    'ef535dfb917d7005d53d42ed9d1a11d1fe72dc2557c08c2bba93ef3eb55c918c':'C4.0',
    '84415bd75c2a2007634019f891e3fff0eae2f722000b38cb14fbbf7a6c88238c':'C3.9',
    'ed92b3426bea4ae08a7c1e7e737fe966a0520edd9990fd83ea2f9a7343ec2d12':'C3.8',
    '0006c18ad42cadf448269dd15a797488f6218e3002bff7172ebd4f15b487e48f':'C3.7',
    'ced5500b3f6f385eee633cf4d9ca9e331b82cac4e62a86ce6d23165a741eecca':'C3.6',
    '92fb82a13462970e81c8b0dbedc8052b5c94b540b7d2e4d60c58d3aa21476fbc':'C3.5',
    '6cd6eb01118fbe2b032eaf963b04b220492d58a77ff55dfc01f0c91c3e1902eb':'C3.4',
    '64e6b0206f17f58fa4724a5daa45a4dcd10a2f687d9210ce0d0f26846144f284':'C3.3',
    '7035b3ec38e335f34b23b9b1864e595720110cccecaa88ee730740e76f0a7b9d':'C3.2',
    'b2e7c6b6370534d78f5472f92d9d66b5becffcbe6189d7c08b70ba5bba1e4e0a':'C3',
    'e5b847772c7b6a2b1e4f628b327a581a22a28f37139a7b1f13f3012e23e76e0e':'C3.1',
}
ROOTBOOT='b8a6c993d0b52aa111c28e3d9046e170a8885d3e28900cc0e1f092b893c4aa64'
PLAIN='f3f003511f37f9ad88a912511aa766afa6c508ee74d5c1a26ec0d165bc093358'
KERNEL='5b1215d3dedd46f994d40f74471d9e2a2a7285fba4a95083600abd445dff01bb'
def release(system):
    ident=digest(system)
    require(ident in PRODUCTS,'system not on fixed list')
    rev=PRODUCTS[ident]
    return ident,rev,'SM-G5309W-Rev11-Android12L-ARM32-'+rev+'-Lite'
def package(system,boot,hw1,stage,retest=True):
    require(os.getuid()!=0 and stage.resolve()==stage and not stage.exists(),'fresh stage')
    ROM,rev,ARCHIVE=release(system)
    require(digest(system)==ROM and system.name=='system.img' and system.stat().st_size==SYSTEM,'system')
    bs=digest(boot)
    require(bs in (ROOTBOOT,PLAIN) and boot.stat().st_size<BOOT,'expected boot')
    head,parts,cmd,tail=read_image(boot.read_bytes())
    require(head[10]>>25==12 and tail==FOOT and sha256(parts[0])==KERNEL,'kernel')
    mode='Magisk311' if bs==ROOTBOOT else 'NoRoot'
    name=ARCHIVE+'-'+mode+'.zip'
    source=tools.parent/'legacy/hw1/HW1/full/update.c'
    tests.CHECK=hw1/'Packages/SM-G5309W-R11-01-CHECK-ONLY.zip'
    for p,h in [(source,'49f8409296857559f3ec4d7d8f409d35ecfb60e6bdb6ab01838536d97eaa8c36'),
          (tests.CHECK,'c11fee091fee6b3751b5daaf8d8d3cce9f3d14b192f6132503b8d2931d1cae85'),
          (Path(pkg.__file__),'bb2578392636cf706a3cf6ebf3e7adc376fdd43cae3030995b5b6160145becd4'),
          (Path(tests.__file__),'f0867ad528b5e4de86396c45ae3d9880a15ef538b441cff0e8fc82de766ca0d0')]:
        require(digest(p)==h,p.name)
    stage.mkdir(mode=0o700)
    shutil.copyfile(boot,stage/'boot.img')
    original=source.read_text()
    title='Android 11 R11.4 Lite HW1   Magisk 31.1'
    require(original.count(title)==1,'expected label')
    code=original.replace(title,'Android 12L API 32   '+rev+' Lite   '+mode)
    h='#define SYSTEM_SHA256 "'+ROM+'"\n#define BOOT_SHA256 "'+bs+'"\n#define BOOT_IMAGE_LEN '+str(boot.stat().st_size)+'ULL\n'
    installer=pkg.compile_updater(stage,code,h)
    pkg.R=system.parent
    target=pkg.archive(stage,name,installer)
    with zipfile.ZipFile(target) as z:
        require(set(z.namelist())=={tests.BIN,'META-INF/com/google/android/updater-script','system.img','boot.img'},'ZIP members')
        with z.open('system.img') as stream:require(hashlib.file_digest(stream,'sha256').hexdigest()==ROM,'system readback')
        require(sha256(z.read('boot.img'))==bs and z.read(tests.BIN)==installer,'package identity')
    tests.TOP=tests.W=stage
    tests.B=system.parent
    tests.ZIP=target
    count=0
    if retest:
        with tempfile.TemporaryDirectory(dir=stage) as tmp:
            lab=tests.Lab(tmp)
            lab.probes()
            lab.full('arm',target)
            f=lab.dev['boot']
            lab.remember()
            stamp=(f.stat().st_mtime_ns,digest(f))
            lab.run('matching C3 boot reused',0,arch='host',exe='install-fixture',argv=['3','1',target],writing=True)
            require(lab.count>=38 and (f.stat().st_mtime_ns,digest(f))==stamp and digest(lab.dev['system'])==ROM,'repeat')
            count=lab.count
    result={'zip':name,'sha256':digest(target),'bytes':target.stat().st_size,'installer':sha256(installer),
        'system':ROM,'boot':bs,'tests':count,'mode':mode,'kernel':KERNEL,'model':'SM-G5309W','sdk':32,
        'abi':'armeabi-v7a','changes':['system','boot'],'trial_timer':False,'device_tested_by_this_script':False}
    (stage/'report.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print('PASS full',mode,count,result['sha256'])
if __name__=='__main__':
    require(len(sys.argv) in (5,6) and (len(sys.argv)==5 or sys.argv[5]=='--reproduce'),'arguments')
    package(*[Path(q) for q in sys.argv[1:5]],retest=len(sys.argv)==5)
