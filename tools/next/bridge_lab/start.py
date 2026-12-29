"""Start Android under the isolated 3.10 ARM64 Rev11 virt configuration. No hardware access."""
from pathlib import Path
import hashlib,os,sys,shutil,subprocess as sp,json,tempfile,stat,argparse,re
from vendor_lab.proof import check,sha,dump
root=Path(__file__).resolve().parents[1]
system='3da67b9e5f977b54b661a9aab3a8ce75b962574293825608a7137bab73102bda'
boot='310ae0af857bd632f87d98ddf1da6e9d337a55e80ca5dadff9f8880fd52ec971'
appsums={
    'TestInput.apk':'64e31f0c90b56c5fe205bf6c87c10dfeb7e11ff424354f75f5218e49932fa4e2',
    'Weichi64.apk':'b09f994527ef1c468aa3ed5e8594e000473ef44e6ae7ba04240cf2dfbc517bc0',
    'Probe32.apk':'21182cf82aa3651e295e2ed53c15b292b77deee6bbb65cd5dd364fdb6a803752',
    'Probe64.apk':'0decd0e8332305fd547ef2dc8b2483762b22365748ac204d0a7a86393f2152b5'}
mediasums={'Audio.apk':'14d71cfd8252929088f604b0c86aa1c3ebdaa4b3b88bf4bea6bccb620a84248c'}
switch_apks={**appsums,**mediasums,
    'Image32.apk':'7c32484149eeedc4c4ee80a8df8995fcc008afca1cfdbbfdb18face15156654d',
    'Image64.apk':'fc1012642d97c13b4b2f5baecfca932a26199422d6183d1f5d4678dbf5895a95'}
from bridge_lab.overlay import base,kernel,ipc_kernel,missing
route_apks={'Route.apk':'9bb7e16d99ce34b1addd486e8233f77c205cad80dd5e4ff3cba41794fcc80f58'}
session_apks={'Route.apk':'9d70bfbebb1eb7c3d77c9c4e294847ee95a5d555b919d440ceedda9360d23f0b'}
module_images={
    'alias':'76721b094c66734f6e4344267225d360ded5c67fbff17ef53bc03ffbe7a3793e',
    'plain':'2d43bd119a798c6be8386a302031b3ef3e0a06549543d86ee9d65d7a9faaa45c',
    'select':'4ead82eaf648e03e52343107e095783f8e313d59d3c4c9a000d30ee3dc0ce149'}
modes={
    'apps':base,
    'before':missing,'route':base,
    'normal':'383bb54734d42f3d514f1565754e6e4cb259c555ad3cfa0e8509c9a7482f0aad',
    'middle':'d8cf9eb384b2bb0d4a26df9f41bb39bfef3fb63db90eb5e02e09b38fd06d2d7c',
    'light':'6b9ea6f429fec298b90638a60ce887ba70e2a27d767465b286b509701f393de6',
}
fixed={
    'alias':'889871130183661862941202cc54d16bbd7c6f1fbe3dcf6ee8a53e8f9de2f0c3',
    'apps':'af264356c6bd06ed2e421dc713f2a0c492cb683d50a14247fbfc2772865d0dc0',
    'light':'d28c9d6cd3bf9cf1df75cbb333dd5f90be7b15ebbb49832bc8dbe317c8936975',
    'middle':'22ce4e651866547258eeaee3389592922c0dedf0695ab05e5fa87532c242683d',
    'normal':'d9b36a22b725ceba05c45e3368df1b9230a4266a3b8913cb631d82804c1b2642',
    'plain':'f612cdb6f1d64156c759cbc5ac1d87717fe744ac5b1a5ad860921ed74f5ee94c'}
profiles=('normal','middle','light')
def launch(src,build,d,limit,multi=False,capture=False,trial=False,apps=False,media=False,switch=False,route=False,session=False):
    check(os.name=='posix' and os.getuid()!=0 and not d.exists() and not d.is_symlink(),'fresh WSL directory')
    img=src/'system.ext4'; ram=src/'first.gz'; v=build/'arch/arm64/boot/Image'
    check(all(f.is_file() and not f.is_symlink() for f in [img,ram,v,build/'.config']),'regular files')
    expected=system
    if trial:
        f=src/'trial.json'
        check(f.is_file() and not f.is_symlink() and src.resolve().parent==Path(os.environ['LAB'])/'abi-dual/older','trial location')
        meta=json.loads(f.read_bytes())
        check(meta['parent']==system and meta['init']==boot and re.fullmatch('trial[0-9]{2}',src.name),'trial parent')
        expected=meta['system']
    check(sha(img)==expected and sha(ram)==boot,'Android 12L virtual device')
    cfg=(build/'.config').read_text().splitlines()
    check(all(s in cfg for s in ['CONFIG_ARCH_VEXPRESS=y','# CONFIG_ARCH_MSM is not set','CONFIG_COMPAT=y',
          'CONFIG_ARM64=y','CONFIG_SECCOMP_FILTER=y','CONFIG_SECURITY_SELINUX=y','CONFIG_VIRTIO_BLK=y']),'isolated virt config')
    check(v.read_bytes()[56:60]==b'ARM\x64','kernel')
    monitor=root/'monitor_init.py'
    check(sha(monitor)=='675c99e4130925cc7c059f7876d9d1ec2cc487e8cb9cfa38d38781f9f9e3d72a','QEMU monitor')
    check(30<=limit<=4000 and ',' not in str(src)+str(d)+str(v),'parameters')
    d.mkdir()
    flags=('console=ttyAMA0,115200 earlyprintk=pl011,0x9000000 rdinit=/init panic=2 loglevel=7 ctc_qemu_check=rev11 '
           'androidboot.hardware=ctcvirt androidboot.console=ttyAMA0 androidboot.fstab_suffix=ctcvirt '
           'androidboot.boot_devices=virtio-mmio androidboot.serialno=CTCLAB video=vfb:540x960-32 vfb.videomemorysize=8388608')
    args=[sys.executable,'-IBu',monitor,str(limit),'qemu-system-aarch64','-L',Path(os.environ['LHOST'])/'usr/share/qemu',
          '-nodefaults','-no-user-config','-no-reboot','-nic','none','-display','none','-serial','stdio','-monitor','none',
          '-machine','virt,gic-version=2,highmem=off','-global','virtio-mmio.force-legacy=true',
          '-cpu','cortex-a53','-smp','4','-m','1024M','-kernel',v,'-initrd',ram]
    if multi:args+=['-accel','tcg,thread=multi']
    else:args+=['-accel','tcg,thread=single','-icount','shift=0,align=off,sleep=off','-rtc','clock=vm']
    rng='CONFIG_HW_RANDOM_VIRTIO=y' in cfg
    if rng:args+=['-object','rng-builtin,id=ctcrng','-device','virtio-rng-device,rng=ctcrng']
    check(sum(map(bool,(apps,route,switch)))==1,'test type')
    check(trial and capture and multi and not media,'R9 modes')
    check(sha(v) in (kernel,ipc_kernel) and sha(build/'.config')=='a39425d1e6ae0350a6b03f2c8fa47387db60c986569a225047acdbba466434fd','R9 VM')
    check(expected in ({base,fixed['apps']} if apps else {base,missing,*module_images.values(),fixed['apps'],fixed['plain'],fixed['alias']}
          if route else {table[name] for table in (modes,fixed) for name in profiles}),'R9 disk')
    if session:check(route and expected==fixed['alias'],'settings test')
    apks=switch_apks if switch else session_apks if session else route_apks if route else appsums
    dump(d/'config.json',dict(image=sha(v),system=expected,init=boot,config=sha(build/'.config'),flags=flags,rng=rng,
                              apps=apks,
                              multi=multi,limit=limit,capture=capture))
    with tempfile.TemporaryDirectory(dir=d) as temp:
        tmp=Path(temp)
        if apks:
            folder=tmp/'blank/local/tmp/ctc-lab-apps'
            folder.mkdir(parents=True)
            for f,h in apks.items():
                lab=Path(os.environ['LAB'])
                origin=lab/('app-tests/verified' if f.startswith('Probe') else 'abi-dual/merged02')/f
                if f in mediasums:origin=lab/'abi-dual/measure01/demo'/f
                check(sha(origin)==h and not origin.is_symlink(),f)
                shutil.copyfile(origin,folder/f)
                (folder/f).chmod(0o644)
        for name,size in [('cache',256),('data',3072)]:
            blank=tmp/(name+'.ext4')
            with blank.open('xb') as f:f.truncate(size*1024*1024)
            seed=['-d',tmp/'blank'] if apks and name=='data' else []
            sp.run(['mke2fs','-q','-F','-t','ext4',*seed,'-L',name,'-b','4096','-m','0','-O',
                    '^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file',blank],check=True)
            args+=['-drive',f'file={blank},if=none,id={name},format=raw','-device','virtio-blk-device,drive='+name]
        args+=['-drive',f'file={img},if=none,id=system,format=raw,readonly=on','-device','virtio-blk-device,drive=system',
               '-append',flags]
        env=dict(os.environ,CTC_CAPTURE=str(int(capture)),CTC_APP_PROBE=str(int(bool(apks))))
        with (d/'console.log').open('xb') as f:
            rc=sp.run(args,stdin=sp.DEVNULL,env=env,stdout=f,stderr=sp.STDOUT).returncode
        trace=(d/'console.log').read_bytes()
        if capture and b'CTC_LAB_PROBE_STARTED' in trace:
            names=['identity.txt','display.png','display.txt','display.sha256','home-layers.txt','home-power.txt',
                   'home-display.txt','home-window.txt','issues.txt']
            if media or switch:names+=['codec.txt','memory.txt']
            if switch:names+=['switch.txt']
            if route:names+=['route.txt']
            if apps:
                names+=['weichi.txt','ime.txt']
                names+=[a+'.'+ext for a in ['app32','app64'] for ext in ('txt','png','sha256')]
                names+=[a+'.'+ext for a in ['weichi','maximum','keyboard','chinese'] for ext in ('xml','png','sha256')]
            for n in names:
                r=sp.run(['debugfs','-R','cat /local/tmp/ctc-lab/'+n,tmp/'data.ext4'],stdout=sp.PIPE,stderr=sp.PIPE,check=True)
                if r.stdout:(d/n).write_bytes(r.stdout)
        report=dict(log=sha(d/'console.log'),rc=rc,mounted=b'EXT4-fs (vda): mounted' in trace,
                    started=b'CTC_LAB_PROBE_STARTED' in trace,boot=b'CTC_BOOTCOMPLETE=1' in trace,
                    finished=b'CTC_LAB_PROBE_FINISHED' in trace,panic=trace.count(b'Kernel panic'),
                    fatal=trace.count(b'FATAL EXCEPTION')+trace.count(b'Fatal signal ')+trace.count(b'received fatal signal'))
        if rc==0 and capture:
            required=['identity.txt','display.png','display.txt','display.sha256','home-layers.txt','home-power.txt']
            if apps:required+=['weichi.txt','ime.txt','app32.txt','app64.txt','maximum.png','chinese.png']
            if media or switch:required+=['codec.txt','memory.txt']
            if switch:required+=['switch.txt']
            if route:required+=['route.txt']
            report['missing']=[x for x in required if not (d/x).is_file()]
            if report['missing'] or report['fatal'] or not report['finished']:rc=4
            if apps and (b'CTC_LAB_WEICHI_STATUS=0' not in trace or b'CTC_LAB_FCITX_STATUS=0' not in trace):rc=5
            if (media or switch) and b'CTC_LAB_CODEC_RESULT=0' not in trace:rc=6
            if switch and b'CTC_LAB_SWITCH_RESULT=0' not in trace:rc=9
            if route and b'CTC_LAB_ROUTE_RESULT=0' not in trace:rc=10
            if (media or switch) and not rc:
                from legacy_lab.checks import codecs
                try:codecs(d)
                except ValueError as ex:
                    report['test_failure']=str(ex)
                    rc=7
            if apps and not rc:
                from legacy_lab.checks import apps as verify_apps
                try:verify_apps(d)
                except ValueError as ex:
                    report['test_failure']=str(ex)
                    rc=8
        report['rc']=rc
        dump(d/'boot.json',report)
        print(report)
        return rc
