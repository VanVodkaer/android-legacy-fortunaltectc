"""Read-only verification of the ARM32 experiment. Python 3.11 or newer, no adb."""
from pathlib import Path,PurePosixPath
import sys,os,gzip,hashlib,re,struct,collections
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'Source/armv7_lab'))
from delta import check,sha
from results import read,validate,systems,settings,route
from probe import lines
zk={'virt':'4e142a752851276a5c8884a95667c6417c001a634fa277e00c011465da79c4d2',
    'board':'10a5cdc2d96e20990ffc95570b6cb06172d3ec634da3cf28b29cd17cbd384212'}
info={'board':('c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd',
               '6e5cc77779ac1d768e9d6b921bee1b9ded8ebbc606ad390f73e0aea1a477954e',
               '220a08f8e4c71aa5e809f62f8c90a1eedb2c9414b42db43d8156b3f6e0ddcc1a',285,3187,4332,112),
      'guest':(systems['r2'],systems['isolated'],'4cf16c3338fe35e2b60f3ce85b0efd85cdc35367f4448f46326ad78014de4d21',289,3192,4338,108)}
def files():
    listed=set()
    for row in (base/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        digest,key=row.split('  ',1)
        check(not set(key)&set(':\\\0') and not key.startswith('/') and not set(key.split('/'))&{'','.','..'}
           and key==PurePosixPath(key).as_posix() and key not in listed,key)
        f=base/key
        check(f.resolve()==f and f.is_file() and not f.is_symlink() and sha(f)==digest,key)
        check(f.suffix.lower() not in {'.img','.bin','.ext4','.zip','.exe','.tar','.key','.keystore'},key)
        listed.add(key)
    for name in ['verify_r3.py','replay.py','Kernel/vfs32.diff','Kernel/notify32.diff','Kernel/COPYING',
          'Source/armv7_lab/probe.py','Virtual/run_android_lab.py','BoardOnly/zImage.gz','Virtual/zImage.gz']:
        check(name in listed,name)
    print('文件校验通过，共',len(listed),'个文件。')
def kernels():
    k=base/'Kernel'
    for n,v in [('vfs32.diff','14b7be09f254b5d6c2c71c9dd60f01ed916f8e00bee19946defe2ecc8dec9aba'),
                ('notify32.diff','f3a1e081eeeb3836437891831889dab9ce2eadb4277a2e3ee177ad6836898c0b')]:
        check(sha(k/n)==v,n)
    for name,d in [('board','BoardOnly'),('virt','Virtual')]:
        v=read(k/(name+'-build.json'))
        check(v==read(k/(name+'-repeat.json')) and v['target']==name,'独立复编')
        check(sha(k/(name+'.config'))==v['hashes']['config'],'内核配置')
        z=gzip.decompress((base/d/'zImage.gz').read_bytes())
        check(hashlib.sha256(z).hexdigest()==v['hashes']['zImage']==zk[name] and z[36:40]==bytes.fromhex('18286f01'),'内核')
        s=v['test'];table=s['checked']
        check(table['397']=='sys_statx' and all(table[str(i)]=='sys_ni_syscall' for i in range(386,400) if i!=397),'入口')
        check(s['test_vfb']==(name=='virt') and len(s['msm'])==(8 if name=='board' else 0),'用途')
        check(len((k/(name+'-warnings.txt')).read_text(encoding='utf8').splitlines())==(8 if name=='board' else 13),'构建告警')
    b=read(base/'BoardOnly/boot.json')
    check(b['source']=='c2e98363b80c9733f807559bc3cc2d8513588cab3d20c2a10fc1e41ae2238355' and
        b['sha256']=='7c5761f3aa9b04631badbb179edb7995f5a77822c9a2a329dc46fcba4888f0c4' and
        b['zImage']==zk['board'] and b['changed_header_indexes']==[1,13] and b['lab_only'] and not b['physical_test'] and
        b['qcdt']=='76f92de7d50d0b707777a232f7f1a4eb0df7eaaee2261b27faf8b21f0fa93baa' and
        b['ramdisk']=='4b3e8a31549bea0b4e04dfff8f6de333e4ccf4ed9303b0f7f2e64f5e373f3b1c','板级启动镜像')
    h=sha(base/'Virtual/initramfs.gz')
    check(h=='331df40a267539bcb0b35745b78ae2218d248b535a60e05f8ee5eb709f0e1753','测试内存盘')
    for name in ('first','repeat'):
        a=read(base/'Evidence'/('abi-'+name+'.json'))
        check(a['rc']==0 and a['observed']==lines and a['kernel']==zk['virt'] and a['initrd']==h,'ABI')
    print('两种内核分别复编一致，两个独立虚拟启动的文件属性与 Binder 检查通过。')
def images():
    for mode,name in [('board','BoardOnly'),('guest','Virtual')]:
        f=base/name
        a=read(f/'audit.json')
        m=read(f/'references.json')
        prior,expected,patch,blocks,same,attrs,free=info[mode]
        data=gzip.decompress((f/'image.delta.gz').read_bytes())
        check(sha(f/'image.delta.gz')==a['patch']==patch and a['patch_raw']==hashlib.sha256(data).hexdigest(),'差分')
        check(a['parent']==prior and a['system']==expected and a['blocks']==blocks and a['profile']=='isolated' and a['fsck'],'系统')
        check(len(data)==8+blocks*4100 and data[:8]==b'CTCVM001','长度')
        ids=[struct.unpack_from('<I',data,o)[0] for o in range(8,len(data),4100)]
        check(ids==sorted(set(ids)) and ids[-1]<358400,'块号')
        check(m['image']==prior and not m['external'] and m['elf']==1419 and m['files']==a['removed'] and
            m['scanned']==same+len(a['changes'])+4 and not m['shared'] and not a['validation']['shared'],'依赖')
        check(set(m['files'])=={'/system/vendor/lib/hw/android.hardware.soundtrigger@2.'+str(i)+'-impl.so' for i in range(4)},'可选模块')
        check(a['unchanged']==same and a['same_links']==713 and a['same_attributes']==attrs and
            a['free_kib']-a['before_free_kib']==free,'文件与标签')
        check(a['apk']['modified']==settings and a['apk']['unchanged']==32 and
            ('/system/etc/ctc-postboot.sh' in a['changes'])==(mode=='guest'),'设置与测试脚本')
    meta=read(base/'Evidence/guest.json')
    check(meta['arch']=='arm' and meta['sdk']==32 and meta['guest_system']==systems['isolated'] and
          meta['sha256']['system.ext4']==systems['isolated'] and meta['sha256']['zImage']==zk['virt'] and
          sha(base/'Virtual/Route.apk')==meta['sha256']['Route.apk']==route and
          sha(base/'Virtual/run_android_lab.py')==meta['sha256']['run_android_lab.py']=='972c4b1d7cf7da2c8b83b962289adb674baf62d2db48d0d22d1a81f86be4f8e3','虚拟机')
    print('已核对两个离线差分、语音唤醒库引用和卷上文件清单。')
def boots(complete=True):
    tests=[('r2','r2',True),('control01','control',False),('declaration01','declaration',False)]
    if complete:tests+=[('isolated01','isolated',True),('replay01','isolated',True)]
    ref=None
    for n,mode,full in tests:
        f=base/'Evidence'/n
        obs,data=validate(f,mode,full)
        if data:
            check(data==read(f/'audio.json'),n)
            if ref is None:ref=data['curves']
            else:check(data['curves']==ref,'音量映射不同')
        c=obs['events']
        print(n,'文件查询错误',c['statx'],'Binder 通知错误',c['notify'],'音频服务重启',c['kill_hal'],'音量错误',c['curves'])
def main(complete=True):
    files();kernels();images();boots(complete)
    print('只读核验完成。没有操作手机。')
if __name__=='__main__':main()

