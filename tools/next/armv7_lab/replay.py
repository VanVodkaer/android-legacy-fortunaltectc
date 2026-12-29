"""ARMv7 R3 replay. Use a private in-memory system image only, no phone or USB."""
from pathlib import Path
import os,sys,gzip,subprocess as sp,argparse,tempfile,shutil,hashlib,struct,json,tarfile
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home))
import verify_r3 as verify
from delta import check,sha
from results import validate,systems,read
from probe import run as test
archive='SM-G5309W-Rev11-Android12L-ARM32-R2-lab.tar.gz'
archive_sha='c53818562467a454dd8a0ffef3a366ae784d189c11b01960b0d95e25a7044553'
parent='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd'
vm=home/'Virtual'
board=home/'BoardOnly'
def inflate(f,digest):
    data=gzip.decompress(f.read_bytes())
    check(hashlib.sha256(data).hexdigest()==digest,f.name)
    return data
def recover(tw,which):
    f=home.parent/'Android12L-ARM32-R2'/archive
    check(f.is_file() and f.resolve()==f and sha(f)==archive_sha,'R2 主档案')
    names={'demo/system.ext4'}|({'board/boot.img',*('tools/'+name+'.py' for name in ('bootimage','raw_ext4','verify12','abi12'))}
        if which=='board' else {'demo/'+k for k in ('Probe32.apk','TestInput.apk','WeichiARMv7.apk',
            'first.gz','guest.json','monitor_init.py','virtual.delta')})
    with tarfile.open(f,'r|gz') as z:
        for item in z:
            if item.name not in names:continue
            names.remove(item.name)
            p=tw/Path(item.name).name
            check(item.isreg() and 0<item.size<=1468006400 and not p.exists() and not p.is_symlink(),item.name)
            with z.extractfile(item) as x,p.open('xb') as y:shutil.copyfileobj(x,y,1024*1024)
            check(p.stat().st_size==item.size,item.name)
            if not names:break
    disk=tw/'system.ext4'
    check(not names and sha(disk)==parent,'R2 盘')
    return disk
def apply(tw,f,raw,source,expected,blocks):
    check(tw.resolve()==tw and tw.stat().st_uid==os.getuid() and tw.stat().st_mode&0o077==0 and tw.name.startswith('tmp')
       and f.resolve()==tw/'system.ext4' and f.stat().st_nlink==1 and f.stat().st_size==1468006400
       and sha(f)==source,'只接受私有临时盘')
    check(len(raw)==8+4100*blocks and raw[:8]==b'CTCVM001' and 0<blocks<32768,'差分长度')
    last=-1
    with f.open('r+b') as out:
        for i in range(8,len(raw),4100):
            off=struct.unpack_from('<I',raw,i)[0]
            check(last<off<358400,'差分排序')
            out.seek(4096*off)
            check(out.write(raw[i+4:i+4100])==4096,'数据块')
            last=off
    check(sha(f)==expected,'还原后的文件指纹')
def materialize(t,which):
    disk=recover(t,which)
    if which=='guest':
        old=t/'virtual.delta'
        check(sha(old)=='080f11403466bfb9ebdfc0257537ef16a55d48ad5c2ff71eabf5093102ccdb00','R2 虚拟差分')
        apply(t,disk,old.read_bytes(),parent,systems['r2'],(old.stat().st_size-8)//4100)
    p=board if which=='board' else vm
    meta=read(p/'audit.json')
    patch=p/'image.delta.gz'
    check(sha(patch)==meta['patch'],'R3 差分')
    apply(t,disk,inflate(patch,meta['patch_raw']),meta['parent'],meta['system'],meta['blocks'])
    sp.run(['e2fsck','-fn',disk],check=True,stdout=sp.DEVNULL)
    print('文件系统一致，SHA-256',meta['system'])
def write(target,result):
    with target.open('x',encoding='utf8') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
def phone_check(t,dest):
    materialize(t,'board')
    sys.path.append(str(t))
    from board import construct
    k=t/'zImage'
    k.write_bytes(inflate(board/'zImage.gz',verify.zk['board']))
    blob,report=construct(t/'boot.img',k)
    check(report==read(board/'boot.json') and len(blob)==6977552,'启动镜像')
    write(dest/'boot.json',report)
    print('板级文件仅在内存临时目录中重建，已核对设备树、镜像头和内核，仅保存核验报告。')
def guest(t,dest,mode):
    k=t/'zImage'
    k.write_bytes(inflate(vm/'zImage.gz',verify.zk['virt']))
    if mode=='abi':
        test(k,vm/'initramfs.gz',dest/'abi.log')
        return
    materialize(t,'guest')
    stored=read(home/'Evidence/guest.json')
    check(sha(t/'guest.json')=='bd98ee81aa93a7a22f4c32a2ee07911f173aa3a1d5d57dde6e58f8b662d16077','R2 输入')
    for n in ('Route.apk','run_android_lab.py'):shutil.copyfile(vm/n,t/n)
    for n,v in stored['sha256'].items():check(sha(t/n)==v,n)
    (t/'guest.json').write_text(json.dumps(stored,sort_keys=True,indent=2)+'\n')
    out=dest/'run'
    full=mode=='apps'
    extra=['--ui-cycle','--weichi','--ime'] if full else []
    print('虚拟机开始冷启动，系统盘只读，应用和输入内容来自固定测试。')
    sp.run([sys.executable,'-IBu',t/'run_android_lab.py',out,'--limit','2200','--multi','--apps',*extra],check=True)
    obs,audio=validate(out,'isolated',full)
    write(out/'findings.json',obs);write(out/'audio.json',audio)
    print('验证完成，检查了两种采样率、四条音量曲线和音频服务启动次数。')
def main(mode,out):
    check(os.name=='posix' and os.getuid()!=0,'使用 WSL 的普通用户')
    check(out.resolve()==out and out.is_relative_to(Path.home().resolve()) and out.parent.is_dir()
          and not (out.exists() or out.is_symlink() or set(str(out))&set(' ,\r\n')),'主目录中全新输出路径')
    verify.files()
    verify.kernels()
    verify.images()
    sdk=Path.home()/'g5309w/lab/sysroot'
    if mode!='board':check((sdk/'usr/bin/qemu-system-arm').is_file(),'需要本机的 Ubuntu 实验环境')
    os.environ.update(QEMU_SHARE_DIR=str(sdk/'usr/share/qemu'),LC_ALL='C.UTF-8',
        LD_LIBRARY_PATH=str(sdk/'usr/lib/x86_64-linux-gnu'),PATH=str(sdk/'usr/bin')+':/usr/bin:/bin:/usr/sbin:/sbin')
    check(shutil.disk_usage('/dev/shm').free>(128 if mode=='abi' else 1792)*1024**2,'临时内存空间')
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        if mode=='board':phone_check(Path(tmp),out)
        else:guest(Path(tmp),out,mode)
    print('结果目录',out)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--mode',choices=['abi','audio','apps','board'],default='abi')
    p.add_argument('output',type=Path,nargs='?')
    a=p.parse_args()
    main(a.mode,(a.output or Path.home()/('ctc-r3-'+a.mode+'-'+os.urandom(4).hex())).absolute())

