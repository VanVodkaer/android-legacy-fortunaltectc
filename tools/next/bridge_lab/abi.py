"""Statx ABI tests in the existing R8 synthetic Android harness."""
from pathlib import Path
import os,re,sys,subprocess as sp,shutil,json
from legacy_lab import abi_probe
from vendor_lab.proof import check,sha,read,dump
HERE=Path(__file__).resolve().parent
P=abi_probe.base/'older'
files={
'init.c':'7f1469f9fdcf7acdf6887a28ac9d3f743cfaed8587ef587e4d2ee9038f649025',
'time_test.h':'3ed1a11158c871fa7fb065f67d7c1f05bc797c6fc781ffa185283e75ddbb3a5e',
'virt_rev11.h':'1928a7c0069341496e6404c553d422a863b9948a5cc8ec40b6e412bb2c43c4b9',
'ion_test.h':'f77e294ce6b913d030a1aebcf6fa1506cd5c60def2777fae1e331be3b4045228',
'ctc_ion_abi.h':'1033dab5c735e2b7ea8cdd81af8470750b7611974b63a3972066bf6afdb9b35d',
'root/ctc-hal':'4f7192f9a7196c6fd7cbc146306e4bfce1e3f64fa7876fd4cdda18313b60344f',
'root/pair32':'5c25209620e3350e9c8293eeabf933b3a5575d8bf4cc7ca8bdc94f67e2fcd96d',
'root/pair64':'eb6a48ebe13758132741e97ecd4223f2ae17b2beec11e3d61aa5092d2a6b4991',
'root/test.jar':'f2f139e8ed46dd732695fe5d981d5e4821ee8fa4cc78da3ffda51db505ce7c05'}
def prep(d,ipc=False,reader=None):
    check(d.resolve().parent==P and not d.exists() and re.fullmatch('abi[0-9]{2}',d.name),'new build')
    base=P/'abi06'
    tree=d/'root'
    tree.mkdir(parents=True)
    for f in ('dev','proc','g','brd','sys'):(tree/f).mkdir()
    for n,h in files.items():
        check(sha(base/n)==h,n)
        shutil.copyfile(base/n,d/n)
        (d/n).chmod(0o755 if n.startswith('root/') and n!='root/test.jar' else 0o644)
    if reader is not None:
        check(ipc and reader.resolve()==reader and reader.parent.parent==P.parent/'driver' and
              reader.name=='ctc-hal' and reader.is_file() and sha(reader)==read(reader.parent/'hashes.json')['ctc-hal'],'reader')
        shutil.copyfile(reader,tree/'ctc-hal')
        (tree/'ctc-hal').chmod(0o755)
    shutil.copyfile(HERE/'stat_check.h',d/'stat_check.h')
    if ipc:
        t=d/'init.c'
        t.write_text(abi_probe.edit(t.read_text(),'    if(fd>=0) close(fd);',r'''    unsigned int enabled=1;
    if(fd<0 || r || proto!=8 || ioctl(fd,_IOW('b',16,unsigned int),&enabled))return 1;
    if(ioctl(fd,_IOWR('b',9,int),&proto) || proto!=8 || close(fd))return 1;
    printf("CTC_IPC bits=%zu protocol=8 notify=enabled version_after=8 PASS\n",sizeof(void*)*8);'''))
    t=d/'time_test.h'
    t.write_text('#include "stat_check.h"\n'+abi_probe.edit(t.read_text(),'if (!r) r=ctc_ion_check();',
                               'if (!r) r=ctc_ion_check();\n    if (!r) r=ctc_stat_test();'))
    for cc,home,target,flags in [('aarch64-linux-gnu-gcc',os.environ['LHOST'],'init',['-march=armv8-a','-DCTC_CHECK_VENDOR']),
              ('arm-linux-gnueabi-gcc',os.environ['TOP']+'/cross','compat',['-march=armv7-a','-marm','-mfloat-abi=soft','-DCOMPAT_CHECK'])]:
        sp.run([cc,'--sysroot='+home,*flags,'-O2','-static','-s','-Wall','-Wextra','-Werror','-DCTC_REV11_RUNTIME',
                '-I'+str(HERE.parent),d/'init.c','-o',tree/target],check=True)
    for p in [tree,*tree.rglob('*')]:
        if p.is_dir():p.chmod(0o755)
        os.utime(p,(0,0))
    with (d/'initramfs.gz').open('xb') as f:
        sp.run(['bash','-euo','pipefail','-c','find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 --reproducible | gzip -n -1'],cwd=tree,check=True,stdout=f)
    print(sha(d/'initramfs.gz'))
def stats(data,ipc=False):
    lines=data.splitlines()
    for b in [32,64]:
        check(lines.count(f'STAT_TEST bits={b} cases=8 masks=4 rounds=32 comparisons=1024 errno=6 attrs=0 PASS')==1,'statx '+str(b))
        if ipc:
            check(lines.count(f'CTC_IPC bits={b} protocol=8 notify=enabled version_after=8 PASS')==1,'async '+str(b))
    check('STAT_TEST_FAIL' not in data,'statx')
def run(d,b,source):
    check(d.resolve().parent==P and source.resolve().parent==P and re.fullmatch('abi[0-9]{2}',d.name),'local')
    abi_probe.start(d,b,source)
    a=(d/'console.log').read_text(errors='replace')
    ipc='CTC_IPC bits=' in (d/'init.c').read_text()
    stats(a,ipc)
    lines=[s for s in a.splitlines() if s.startswith(('STAT_TEST','CTC_IPC '))]
    with (d/'excerpt.txt').open('a') as f:f.write('\n'.join(lines)+'\n')
    m=read(d/'passed.json')
    m.update(excerpt=sha(d/'excerpt.txt'),stats=lines)
    dump(d/'passes.json',m)
    print(*lines,sep='\n')
if __name__=='__main__':
    check(os.getuid()!=0,'user')
    if sys.argv[1]=='prep':prep(P/sys.argv[2],'--ipc' in sys.argv[3:])
    elif sys.argv[1]=='run':run(P/sys.argv[2],Path(sys.argv[3]),P/sys.argv[4])
    else:raise ValueError('prep | run')

