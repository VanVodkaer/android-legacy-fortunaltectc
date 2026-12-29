"""Rebuild a 64/32-bit media test guest with a controlled RAM watermarks option."""
from pathlib import Path
import sys,json,subprocess as sp,os,tempfile
from raw_ext4 import Ext4
from memory_lab.archive import check,put,sha,read,dump
from make_android_lab import diff_blocks
from run_android_lab import materialize
from vendor_lab.guest import integrated,edit
post='/system/etc/ctc-postboot.sh'
def prepare(img,media,dest):
    check(os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'new Linux directory')
    check(sha(img)==integrated and sha(media/'guest.json')=='94380fd10648fa66e752ba1b15035a6e70bfb4a96b71adc345dbd32417193f9c','guest')
    g=read(media/'guest.json')
    d=dest/'demo'
    d.mkdir(parents=True)
    for n,v in g['sha256'].items():
        check(sha(media/n)==v,n)
        if n!='system.ext4':put(media/n,d/n)
    p=d/'system.ext4'
    sp.run(['cp','--reflink=auto','--sparse=always',img,p],check=True)
    check(sha(p)==integrated and p.stat().st_nlink==1,'guest copy')
    disk=Ext4(p,readonly=False)
    code=Ext4(media/'system.ext4').read(post).decode()
    code=edit(code,'allocstall_dma|pgscan_kswapd','allocstall_dma|kswapd_low_wmark_hit_quickly|pgsteal_direct|pgsteal_kswapd|pgscan_kswapd')
    code=edit(code,'        cat /proc/pressure/memory || true',
              '''        val=$(cat /proc/sys/vm/watermark_scale_factor 2>/dev/null) && echo "watermark $val" || true''')
    sp.run(['bash','-n'],input=code.encode(),check=True)
    disk.replace(post,code.encode())
    check(disk.read(post)==code.encode(),'snapshot')
    sp.run(['e2fsck','-fn',p],stdout=sp.DEVNULL,check=True)
    script=d/'run_android_lab.py'
    run=script.read_text()
    run=edit(run,'    a=parser.parse_args()',"""    parser.add_argument('--watermark',type=int,choices=[10,40,80,100,160],default=10)
    a=parser.parse_args()""")
    run=edit(run,"        env['CTC_CAPTURE']='1'","        line+=' sysctl.vm.watermark_scale_factor='+str(a.watermark)\n        env['CTC_CAPTURE']='1'")
    run=edit(run,"        result['time_mode']='multi'","        result['watermark']=a.watermark\n        result['time_mode']='multi'")
    compile(run,'run_android_lab.py','exec')
    script.write_text(run)
    g['guest_system']=sha(p)
    g['source_system']=integrated
    g['sha256']={f.name:sha(f) for f in d.iterdir()}
    dump(d/'guest.json',g)
    delta=dest/'test.delta'
    blocks=diff_blocks(img,p,delta)
    check(0<blocks<60,'small test delta')
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        check(sha(materialize(img,delta,Path(temp)/'system.ext4',g['guest_system']))==sha(p),'test restoration')
    dump(dest/'setup.json',dict(guest=sha(d/'guest.json'),image=sha(d/'Image.gz'),blocks=blocks,delta=sha(delta),edits=disk.edits,zram_mib=384))
    print('Prepared integrated test',g['guest_system'],blocks)
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))

