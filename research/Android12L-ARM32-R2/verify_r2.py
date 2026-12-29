#!/usr/bin/env python3
"""Read a CTC 12L archive on Linux or Windows without extracting or executing anything.
Python 3.10+. SHA256SUMS is an integrity check, not a digital signature.
"""
import argparse,hashlib,json,re,sys,tarfile,struct,zlib
from pathlib import Path,PurePosixPath
def require(ok,reason):
    if not ok:raise ValueError(reason)
def split_name(name):
    p=PurePosixPath(name)
    require(name and p.parts and len(name)<512 and all(not part.endswith((' ','.')) for part in p.parts),'file name')
    require(p.as_posix()==name and not p.is_absolute() and '..' not in p.parts
            and not any(c in name for c in '\r\n\\:'),'unsafe path')
    return p
def picture(b,name):
    require(b.startswith(b'\x89PNG\r\n\x1a\n') and len(b)<8*1024**2,name)
    i=8;payload=bytearray()
    while i<len(b):
        size,kind=struct.unpack_from('>I4s',b,i)
        end=i+8+size
        require(end+4<=len(b) and zlib.crc32(b[i+4:end])==int.from_bytes(b[end:end+4],'big'),name+' CRC')
        if i==8:
            require(kind==b'IHDR' and size==13,name+' header')
            w,h,depth,colour,method,filtermode,interlace=struct.unpack_from('>IIBBBBB',b,i+8)
            require((w,h)==(540,960) and (depth,method,filtermode,interlace)==(8,0,0,0) and
                    colour in (2,6),name+' format')
        if kind==b'IDAT':payload.extend(b[i+8:end])
        i=end+4
    require(kind==b'IEND',name+' trailer')
    expected=(1+w*(4 if colour==6 else 3))*h
    obj=zlib.decompressobj()
    raw=obj.decompress(payload,expected+1)
    require(len(raw)==expected and obj.eof and not obj.unused_data and len(set(raw))>16,
            name+' blank or incomplete')
def check_results(get,files,images):
    guest=get('demo/guest.json');arch=guest['arch']
    require(arch in ('arm','arm64') and guest['sdk']==32,'platform')
    dual=arch=='arm64'
    require(guest['source']==('a53' if dual else 'ctc'),'source')
    for key,h in guest['sha256'].items():
        require(len(split_name(key).parts)==1 and files['demo/'+key]==h,key)
    raw=files['demo/system.ext4']
    report=get('verification/image.json')
    require(raw==report['system']['raw_sha256'],'system.ext4')
    detail=get('verification/detail.json')
    require(detail['system']==raw and detail['policy']['permissive_domains']==[],'system policy')
    if dual:
        require('demo/Image.gz' in files and 'demo/virtual.delta' not in files and guest['guest_system']==raw,'AArch64')
        require(files['kernel/ramdisk.img']==report['ramdisk']['sha256']==guest['source_ramdisk'],'AArch64 initrd')
        require(not any(n.endswith('boot.img') for n in files),'unexpected boot image')
    else:
        require('demo/zImage' in files and 'demo/virtual.delta' in files and guest['guest_system']!=raw,'ARM32 delta')
        require(files['board/boot.img']==report['boot']['sha256'] and report['boot']['size']<=13631488,'boot.img')
        require(report['system']['raw_size']==1468006400,'board partition')
        require(get('verification/abi.json')['review_count']==0,'ELF dependencies')
        require(not any(detail['graphics_execmem'].values()),'unexpected virtual graphics permissions')
        require(files['kernel-r2/board-fixed/zImage']==get('verification/rebuilt-board.json')['expected'],'board kernel')
    proof=get('verification/rebuilt-guest.json')
    require(proof['pass'] is True,'kernel rebuild failed')
    if dual:
        key='arch/arm64/boot/Image.gz'
        item=proof['targets'][key]
        require(item['matches'] and item['sha256']==files['demo/Image.gz'],'kernel mismatch')
    else:require(proof['image']==proof['expected']==files['demo/zImage'],'guest kernel')
    checked=get('verification/run/checked.json')
    require(checked['system']==guest['guest_system'],'wrong guest system')
    props=checked['properties']
    expect={'sys.boot_completed':'1','ro.hardware':'ctcvirt','ro.build.version.sdk':'32',
            'ro.zygote':'zygote64_32' if dual else 'zygote32','selinux':'Enforcing',
            'ro.ctc.board':'VIRTUAL-A53' if dual else 'G5309W-A12L-AOI1',
            'machine':'aarch64' if dual else 'armv7l','ro.hardware.egl':'swiftshader',
            'init.svc.zygote':'running','init.svc.surfaceflinger':'running','init.svc.netd':'running',
            'persist.sys.timezone':'Asia/Shanghai','global.ntp_server':'ntp.aliyun.com',
            'global.captive_portal_http_url':'http://connect.rom.miui.com/generate_204',
            'global.captive_portal_https_url':'https://connect.rom.miui.com/generate_204',
            'global.captive_portal_fallback_url':'http://connectivitycheck.platform.hicloud.com/generate_204',
            'global.captive_portal_other_fallback_urls':'https://connectivitycheck.platform.hicloud.com/generate_204'}
    if dual:expect.update({'init.svc.zygote_secondary':'running'})
    else:expect.update({'ro.product.first_api_level':'19','ro.config.per_app_memcg':'false',
                        'acct_owner':'1000/1000/755','shell_group':'1000/1000/750'})
    for k,v in expect.items():require(props.get(k)==v,(k,props.get(k)))
    require(checked['ui_cycle']['density']==[240,252,240] and checked['ui_cycle']['clock_visibility_restored']
            and checked['ui_cycle']['stable_systemui_pid']>0,'SystemUI cycle')
    for name,b in images.items():
        base=PurePosixPath(name).name
        require(checked[base]==files[name],base+' digest')
        picture(b,name)
        require(checked['visible'][base[:-4]]['colors']>8,base+' pixels')
    require('verification/run/display.png' in images,'home screen')
    apps=get('verification/apps.json')
    checks=[]
    for bits in ([32,64] if dual else [32]):
        pkg='org.ctclab.test'+str(bits)
        app='Probe%d.apk'%bits
        on_screen='verification/run/app%d.png'%bits
        x=checked['applications'][pkg]
        abi='arm64-v8a' if bits==64 else 'armeabi-v7a'
        require(apps[app]['verified'] and not apps[app]['permissions'] and apps[app]['sha256']==files['demo/'+app],app)
        require(x['checksum']==2096128 and x['pointer_bits']==bits and x['abi']==abi and
                x['canvas']==[540,960] and x['screen']==files[on_screen] and on_screen in images,pkg)
        checks.append(x['abi'])
    require(len({files[n] for n in images})==len(images),'duplicated screen')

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

    return arch,checks
def verify(archive,expected=None):
    records={};meta={};pictures={};container=hashlib.sha256()
    require(archive.is_file() and not archive.is_symlink(),'regular file only')
    if expected:
        with archive.open('rb') as f:
            for b in iter(lambda:f.read(1024*1024),b''):container.update(b)
        require(container.hexdigest()==expected.lower(),'archive hash mismatch')
    total=0
    with tarfile.open(archive,'r|gz') as tar:
        for entry in tar:
            name=entry.name
            split_name(name)
            total+=entry.size
            require(total<3*1024**3,'unexpected archive size')
            require(not name.lower().endswith(('.jks','.pass','.p12','.pfx','.keystore','.pem','.pk8','.key','.bat','.lnk')),'unapproved file type')
            require(len(records)<900 and name not in records and entry.type in (tarfile.REGTYPE,tarfile.AREGTYPE) and not entry.issparse() and entry.isfile() and 0<=entry.size<=3*1024**3,name)
            keep=(name in ['SHA256SUMS','demo/guest.json'] or
                  name.startswith('verification/') and name.endswith(('.json','.png')))
            if keep:require(entry.size<10*1024**2,name)
            h=hashlib.sha256()
            if keep:data=bytearray()
            with tar.extractfile(entry) as f:
                for b in iter(lambda:f.read(1024*1024),b''):
                    h.update(b)
                    if keep:data.extend(b)
            records[name]=h.hexdigest()
            if keep and name.endswith('.png'):pictures[name]=bytes(data)
            elif keep and name=='SHA256SUMS':
                pairs=[line.split('  ',1) for line in data.decode().splitlines()]
                expected_map={n:h for h,n in pairs}
                require(len(expected_map)==len(pairs),'duplicate manifest entry')
            elif keep:meta[name]=json.loads(data)
    require('SHA256SUMS' in records,'missing manifest')
    del records['SHA256SUMS']
    require(records==expected_map,'member integrity')
    arch,abis=check_results(meta.__getitem__,records,pictures)
    print('PASS  Android 12L / API 32  |  QEMU',arch,' | ',len(records),'verified files')
    print('Recorded app tests:',', '.join(abis),' |  540 x 960  |  JNI = 2096128')
    print('This checks the archive and recorded results only. No hardware was accessed.')
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('archive',type=Path)
    a.add_argument('--sha256',help='independently obtained complete archive digest')
    v=a.parse_args()
    try:verify(v.archive,v.sha256)
    except (ValueError,KeyError,TypeError,OSError,tarfile.TarError,EOFError,zlib.error,struct.error) as e:
        print('FAIL:',e,file=sys.stderr);sys.exit(1)

