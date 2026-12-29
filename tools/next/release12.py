"""Private off-line 12L lab exports. An isolated Linux demo, never an installer."""
from export_lab import lab,work,notes,here,check,sha,copy,write,jread,jsave,pack,publish
from pathlib import Path
import os,sys,re,hashlib,json,shutil
import offline_check12 as checker
def files(src,dst,names):
    for n in names:copy(src/n,dst/n)
def folder(src,dst):
    check(src.is_dir() and not src.is_symlink(),src)
    for f in sorted(src.rglob('*')):
        if f.is_file() and '__pycache__' not in f.parts:
            copy(f,dst/f.relative_to(src))
def source(tree,dual):
    src=tree/'sources'
    folder(lab/'release12-baseline01',src)
    files(here,src/'tools/next',[
        'webview_lfs.py','abi12.py','verify12.py','verify_a53.py','check12_detail.py','build_a53.sh',
        'prepare_a53.py','a53_mem.py','a53_devices.py','prepare_gfx_policy.py','virt_buffers.py','virt_overlay.py','make_android_lab.py',
        'check_graphics.py','offline_check12.py','ctc_source.py','CtcRuntime.java','CtcPolicyTest.cpp',
        'virt_check.c','virt_hal.c','virt_hal.h','virt_iio.h','virt_memfd.h','virt_net_check.h','virt_quota.h',
        'check_panel.c','qemu_console.py','run_virt32.sh','run_virt.sh'])
    for f in ('monitor_init.py','run_android_lab.py'):copy(tree/'demo'/f,src/'tools/next'/f)
    for n in ('bootimage.py','raw_ext4.py'):
        copy(here.parent/n,src/'tools'/n)
    folder(here/'app_probe',src/'tools/next/app_probe')
    folder(here/'a53_root',src/'tools/next/a53_root')
    for k in ('arm','arm64'):
        files(lab/'android12-mods/lfs'/k,src/'lfs'/k,['verified.json','webview.apk.pointer'])
    if dual:
        prod=lab/'a53-product'
        copy(here/'a53_ime.py',src/'tools/next/a53_ime.py')
        folder(here/'mobile_app',src/'tools/next/mobile_app')
        files(prod,src/'dual',['all-source-commits.xml','overlay-hashes.json'])
        recorded=jread(prod/'overlay-hashes.json')
        check(all(sha(prod/'overlay'/k)==v for k,v in recorded.items()),'a53 layer')
        folder(prod/'overlay',src/'dual/overlay')
        folder(here/'virtual_input',src/'tools/next/virtual_input')
        copy(here.parent/'ctc11b/probe/build.py',src/'tools/ctc11b/probe/build.py')
        f=lab/'download/fcitx-arm64_src.tar.gz'
        check(sha(f)=='7ab8c59d8ab12f93934ac365697e26f3edabd17908e05a7447c5b5720e500d23','F-Droid sources')
        copy(f,src/'fcitx/org.fcitx.fcitx5.android_112_src.tar.gz')
        files(lab/'guest64a/recipe',tree/'kernel/recipe',['guest64.json','board-source-hashes.json','board.patch','virtual-panel.patch','config','ashmem.patch'])
        files(here,tree/'kernel',['rebuild_guest64.py','build_board64.sh','guest_ashmem.py'])
        q=lab/'download/linux-6.18.71.tar.xz'
        check(sha(q)=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536','kernel base')
        copy(q,tree/'kernel'/q.name)
    else:
        files(lab/'sid32/board-fixed',tree/'kernel/board',['zImage','config'])
        files(lab/'sid32',tree/'kernel/board',['binder-context.json','binder-context.patch','brightness.patch'])
        folder(lab/'arm32/recipe',tree/'kernel/virtual')
        files(here,tree/'kernel',['rebuild12_kernel.py','sid_board.sh','build_v32.sh','rebuild_v32.py','binder_sid.py'])
        q=lab/'download/SM-G5309W-R11.2-source.tar.gz'
        if not q.is_file():q=work/'SM-G5309W-R11.2/Source/SM-G5309W-R11.2-source.tar.gz'
        check(sha(q)=='b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355','kernel base')
        copy(q,tree/'kernel'/q.name)
        files(lab/'emulator-policy32',src/'virtual-policy',['overlay-hashes.json'])
        folder(lab/'emulator-policy32/overlay',src/'virtual-policy/overlay')
def checks32(v):
    d=lab/'logs/stack09a'
    copy(d/'abi-ctc.json',v/'abi.json')
    abi=jread(v/'abi.json')
    raw=jread(v/'image.json')['system']['raw_sha256']
    check(abi['image_sha256']==raw and abi['review_count']==0,'dependencies')
    rows={}
    for n in ['v32-hal','v32-net','v64-oem-java','v64-rev11-java','v64-oem-native','v64-rev11-native']:
        dat=(d/(n+'.log')).read_text(errors='strict')
        check('RESULT PASS' in dat and dat.strip().splitlines()[-1].startswith('PASS '),n)
        subset=[l for l in dat.splitlines() if re.match(r'^(GUEST |NATIVE word|BIONIC_LOAD |BIONIC_SUMMARY |CAMERA_DAEMON_LINKER_LIST |VENDOR_LINKER_LIST |EGL|LEGACY_NET |CTC_POLICY|ANDROID_ART |ANDROID read_only|REGISTERED |RESULT |PASS |CTC_SHELL_STARTED|QUOTA|POLICY|SOCKET|NET_TEST)',l)]
        if n.endswith(('native','hal')):
            check('BIONIC_SUMMARY ok=12 total=12' in dat and 'CAMERA_DAEMON_LINKER_LIST failed=0' in dat,n)
            check(len([l for l in subset if l.startswith('BIONIC_LOAD ')])==12,n)
        else:check('bits=32 result=2096128 PASS' in dat,n)
        rows[n]=subset
    jsave(v/'driver-tests.json',{'system':raw,'runs':rows})
def build(which,tag,build_id):
    dual=which=='a53'
    check(which in ('a53','ctc') and re.fullmatch(('a53' if dual else 'ctc')+r'\d+',tag) and re.fullmatch('[a-z0-9-]+',build_id),'profile')
    directory=lab/'exports12'/(tag+'-'+build_id)
    check(not directory.exists(),'new tag')
    tree=directory/'files'
    stage=directory/'publish'
    stage.mkdir(parents=True)
    test=lab/'guest-tests'/tag
    v=tree/'verification'
    run=test/'run01'
    rec=jread(run/'checked.json')
    check(rec['serial_sha256']==sha(run/'console.log'),'console changed')
    folder(test/'demo',tree/'demo')
    descriptor=jread(tree/'demo/guest.json')
    check(descriptor['source']==which,'device family')
    for n in ['identity.txt','checked.json','ui-cycle.txt','display.png','display.txt','app32.png','app32.txt']+(
           ['app64.png','app64.txt','ime.txt','keyboard.png','chinese.png','second.png',
            'weichi.txt','weichi.png','maximum.png','weichi.xml','maximum.xml'] if dual else []):
        if n!='checked.json':check(rec[n]==sha(run/n),n)
        copy(run/n,v/'run'/n)
    copy(lab/'logs'/('checked-a53.json' if dual else 'checked12.json'),v/'image.json')
    copy(lab/'logs'/('detail-'+which+'.json'),v/'detail.json')
    copy(lab/'app-tests/verified/apps.json',v/'apps.json')
    if dual:
        copy(lab/'mobile64/w02/arm64/app.json',v/'calculator.json')
        copy(lab/'mobile64/w02/arm64/AndroidManifest.xml',v/'calculator-manifest.xml')
        copy(lab/'a53-product/out/target/product/ctcvirt64/ramdisk.img',tree/'kernel/ramdisk.img')
        copy(lab/'guest64a/rebuilt-01.json',v/'rebuilt-guest.json')
    else:
        copy(lab/'los19/out/target/product/fortunaltectc/boot.img',tree/'board/boot.img')
        copy(lab/'arm32/replay-04.json',v/'rebuilt-guest.json')
        copy(lab/'sid32/replay-02.json',v/'rebuilt-board.json')
        checks32(v)
    source(tree,dual)
    proof={f.relative_to(tree).as_posix():sha(f) for f in tree.rglob('*') if f.is_file()}
    images={'verification/run/'+f.name:f.read_bytes() for f in (v/'run').glob('*.png')}
    print('Boot, policy and UI',checker.check_results(lambda n:jread(tree/n),proof,images),flush=True)
    text=(here/('dual12.md' if dual else 'ctc12.md')).read_text()
    inside=text.replace('(Verification/','(verification/').replace('(Apps/Weichi64.apk)','(demo/Weichi64.apk)')
    if dual:inside=inside.replace('发布目录另放了一份相同的','归档内包含')
    write(tree/'README.md',inside)
    copy(here/'offline_check12.py',tree/'offline_check12.py')
    archive=stage/('CTC-cortex-A53-Android12L-ARM64-lab.tar.gz' if dual else 'SM-G5309W-Rev11-Android12L-ARM32-lab.tar.gz')
    pack(tree,archive,3)
    digest=sha(archive)
    checker.verify(archive,digest)
    folder(v,stage/'Verification')
    if dual:copy(tree/'demo/Weichi64.apk',stage/'Apps/Weichi64.apk')
    folder(tree/'kernel/recipe' if dual else tree/'kernel/virtual',stage/'Source')
    copy(here/'offline_check12.py',stage/'offline_check12.py')
    write(stage/'实验报告.md',text+'\n\n## 下载和校验\n\n['+archive.name+']('+archive.name+') 的 SHA-256 为 \x60'+digest+'\x60。\n\n在本目录运行以下命令即可离线核对内容和实测结果。\n\n\x60\x60\x60sh\npython -I -B offline_check12.py '+archive.name+' --sha256 '+digest+'\n\x60\x60\x60\n')
    print('Prepared',stage.name,archive.stat().st_size,digest,flush=True)
def release(which,tag,build_id):
    check(which in ('ctc','a53') and re.fullmatch('[a-z0-9-]+',tag+'-'+build_id),'target')
    stage=lab/'exports12'/(tag+'-'+build_id)/'publish'
    files=list(stage.glob('*.tar.gz'))
    check(len(files)==1,'one artifact')
    archive=files[0]
    digest=sha(archive)
    check(digest in (stage/'实验报告.md').read_text(),'documentation hash')
    checker.verify(archive,digest)
    publish(stage,'Android12L-ARM64' if which=='a53' else 'Android12L')
if __name__=='__main__':{'stage':build,'publish':release}[sys.argv[1]](*sys.argv[2:])

