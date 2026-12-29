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
        require(files['kernel/board/zImage']==get('verification/rebuilt-board.json')['expected'],'board kernel')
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
        if base!='second.png':require(checked['visible'][base[:-4]]['colors']>8,base+' pixels')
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
    if dual:
        fc=guest['ime'];proof=checked['fcitx']
        folder='sources/dual/overlay/device/ctc/ctcvirt64/app/Fcitx5/'
        require(fc==report['fcitx'] and fc['preinstalled'] and fc['versionCode']==112 and
                fc['primaryCpuAbi']=='arm64-v8a' and len(fc['libraries'])==24,'Fcitx system app')
        require(fc['sha256']==files[folder+'Fcitx5.apk']=='8e5de1036aea1f55895b39b4fc25a2d563e7b0663fa2708c86598f81768b106d','F-Droid APK')
        for lib,h in fc['libraries'].items():require(files[folder+'native/'+lib]==h,lib)
        require(proof['pinyin'] and proof['abi']=='arm64-v8a' and proof['application_bits']==64 and
                proof['preinstalled'] and proof['versionCode']==112,'committed Chinese text')
        meta=get('verification/calculator.json')
        results=checked['weichi64']
        require(meta['sha256']==files['demo/Weichi64.apk']==results['apk']=='b09f994527ef1c468aa3ed5e8594e000473ef44e6ae7ba04240cf2dfbc517bc0'
            and not meta['permissions'] and meta['abi']=='arm64' and results['cases']==2
            and results['max']=='18446744073709551615','64-bit application')
        for k in ['keyboard.png','second.png','chinese.png','weichi.png','maximum.png']:
            require('verification/run/'+k in images,k)
        for k in ['weichi.xml','maximum.xml','ime.txt','weichi.txt','app64.txt','app32.txt']:
            require(files['verification/run/'+k]==checked[k],k)
    require(len({files[n] for n in images})==len(images),'duplicated screen')
    return arch,checks
def verify(archive,expected=None):
    records={};meta={};pictures={};container=hashlib.sha256()
    if expected:
        with archive.open('rb') as f:
            for b in iter(lambda:f.read(1024*1024),b''):container.update(b)
        require(container.hexdigest()==expected.lower(),'archive hash mismatch')
    with tarfile.open(archive,'r|gz') as tar:
        for entry in tar:
            name=entry.name
            split_name(name)
            require(name not in records and entry.isfile() and 0<=entry.size<=3*1024**3,name)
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

