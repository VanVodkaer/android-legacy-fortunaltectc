"""Extend the published read-only archive validator with R2-specific checks."""
from pathlib import Path
import hashlib,sys
code=r'''
    require(arch=='arm' and not dual and guest['ime']['preinstalled'],'ARMv7 R2 only')
    require(raw=='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd' and
            guest['guest_system']=='4117ddce15330cd4f121250e1ccdb154de815fe498a0277e00e861ecdbcfc494','system images')
    require(checked['serial_sha256']==files['verification/run/console.log'],'console')
    require(files['board/boot.img']=='c2e98363b80c9733f807559bc3cc2d8513588cab3d20c2a10fc1e41ae2238355','board image')
    k=get('verification/rebuilt-board.json')
    require(k['pass'] and k['config']==files['kernel-r2/board-fixed/config'] and
            k['base']==files['baseline/kernel/SM-G5309W-R11.2-source.tar.gz'] and
            report['boot']['lab_only'] and report['boot']['zImage']==k['actual']==k['expected'] and
            files['demo/zImage']!=k['actual'] and k['actual']=='5651f62911d87e62971dfb5b3713e55c78005038a3c9d7831af0c7d690afdeed','rebuild')
    require(set(k['patches'])=={'binder-context','brightness','compat32','vidc-priority'},'patch list')
    for n,d in k['patches'].items():require(files['kernel-r2/'+n+'.patch']==d,n)
    board=get('verification/system.json')
    virtual=get('verification/emulator.json')
    require(virtual['guest'] and not board['guest'] and board['sha256']==raw and board['fcitx']==virtual['fcitx'],'images')
    for x in [board,virtual]:
        require(x['final_count']==94 and len(x['unchanged'])==93 and x['final_free']>150*1024**2 and
                set(x['removed'])=={'ThemePicker','LiveWallpapersPicker','NetworkPermissionConfig'} and
                x['removed_feature'].endswith('/org.lineageos.health.xml'),'image change list')
        require({'Camera2','Gallery2','LatinIME','webview','TeleService','Dialer','Bluetooth','InProcessNetworkStack',
                 'PlatformNetworkPermissionConfig','Settings','MmsService'}<=set(x['unchanged']),'core APKs')
    ime=board['fcitx']
    require(ime['version_code']==111 and not ime['privileged'] and len(ime['libraries'])==24 and
            files['Fcitx5/org.fcitx.fcitx5.android_111.apk']==ime['apk']==guest['ime']['sha256'] and
            files['Fcitx5/org.fcitx.fcitx5.android_111_src.tar.gz']==ime['source_sha256'],'keyboard')
    require(checked['fcitx']==dict(abi='armeabi-v7a',application_bits=32,versionCode=111,pinyin=True,preinstalled=True),'Pinyin')
    calc=checked['weichi32']
    require(calc['cases']==2 and calc['abi']=='armeabi-v7a' and calc['max']=='18446744073709551615' and
            calc['apk']==files['demo/WeichiARMv7.apk'],'ARMv7 calculator')
    for name in ['Probe32.apk','TestInput.apk','WeichiARMv7.apk']:
        require(apps[name]['verified'] and not apps[name]['permissions'] and files['demo/'+name]==apps[name]['sha256'],name)
    require(all('verification/run/'+n+'.png' in images for n in ['keyboard','first','chinese','weichi','maximum']),'screen samples')
    require('Android Health' in checked['retained'] and 'InProcessNetworkStack' in checked['retained'] and
            props['ctc_optional_health']=='absent' and props['ctc_swcodec']=='running' and props['ctc_media_codec2']=='0','services')
    abi=get('verification/abi.json')
    require(abi['image_sha256']==raw and len(abi['objects'])==135,'native dependency graph')
    for n,item in abi['objects'].items():
        require(not any(item.get(key) for key in ['error','missing_files','missing_symbols','version_review']),n)
    vm=get('verification/separate-vm.json')
    require(not vm['board'] and vm['system']==raw,'generic VM')
    results=vm['results']
    require(results[-1]=='RESULT PASS' and 'BIONIC_SUMMARY ok=12 total=12' in results and
            len([s for s in results if s.startswith('VENDOR_LINKER_LIST ') and s.endswith('failed=0')])==7 and
            any(s.startswith('ANDROID_ART ') and 'bits=32 result=2096128 PASS' in s for s in results),'separate checks')
    for a,b in ((32,64),(64,32)):
        require('BINDER_PAIR client=%d service=%d transactions=128 bytes=261390 PASS'%(a,b) in results,'Binder')
    require(get('verification/replayed.json')=={'board/boot.img':files['board/boot.img'],'emulator/system.ext4':guest['guest_system'],
            'system/system.ext4':raw,'virtual.delta':files['demo/virtual.delta']},'independent replay')
    checks+=['Fcitx5/111', 'Weichi/ARMv7', '12/12 native loads']
'''
def make(base,out):
    raw=base.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='d5d2c1f18e73f271b49f3f0f9962c6c24f1107716450578ddc516bc9365ab81e':raise ValueError('validator baseline')
    t=raw.decode().replace("files['kernel/board/zImage']","files['kernel-r2/board-fixed/zImage']")
    t=t.replace('    return arch,checks',code+'\n    return arch,checks')
    t=t.replace('    p=PurePosixPath(name)',"""    p=PurePosixPath(name)
    require(name and p.parts and len(name)<512 and all(not part.endswith((' ','.')) for part in p.parts),'file name')""")
    t=t.replace("require(name not in records and entry.isfile()","require(len(records)<900 and name not in records and entry.type in (tarfile.REGTYPE,tarfile.AREGTYPE) and not entry.issparse() and entry.isfile()")
    t=t.replace('    with tarfile.open(', '    total=0\n    with tarfile.open(').replace('            split_name(name)',"""            split_name(name)
            total+=entry.size
            require(total<3*1024**3,'unexpected archive size')
            require(not name.lower().endswith(('.jks','.pass','.p12','.pfx','.keystore','.pem','.pk8','.key','.bat','.lnk')),'unapproved file type')""")
    t=t.replace('    if expected:',"    require(archive.is_file() and not archive.is_symlink(),'regular file only')\n    if expected:")
    compile(t,'verify_r2.py','exec')
    out.write_text(t)
if __name__=='__main__':make(*[Path(s) for s in sys.argv[1:]])
