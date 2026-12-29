"""Seed exactly the host-compiled ART pair for the lab MediaProvider on blank QEMU storage."""
from pathlib import Path
import subprocess as sp,os,json,sys,hashlib,re
manifest='800cda86af5a347710009552674e4c7290e4a9d953fa2852f5fe577ba310c58c'
origin='effaa20c18785d3bb151a7864054c4cdddde3c7b45443cef98e6defca2fda570'
system='34d7ddd93dc0f6a86e8ca4a9a19cd29a5c6b562350990dc896f3d28577ed6543'
key='apex@com.android.mediaprovider@priv-app@MediaProvider@TP1A.220624.019@MediaProvider.apk@classes.'
def check(b,why):
    if not b:raise ValueError(why)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def seed(disk,source,target_system):
    check(sys.platform=='linux' and os.getuid()!=0 and target_system==system,'目标系统不符')
    root=disk.parent
    check(disk.parent.parent==Path('/dev/shm') and disk.name=='data.ext4' and disk.is_file() and disk.resolve()==disk
          and disk.stat().st_nlink==1 and root.stat().st_uid==os.getuid() and root.stat().st_mode&0o077==0
          and disk.stat().st_size==3*1024**3 and re.fullmatch('tmp[a-z0-9_]+',root.name),'仅处理本次临时空盘')
    check(sha(source/'files.json')==manifest,'预编译清单校验失败')
    report=json.loads((source/'files.json').read_bytes())
    check(report['apk']==origin and set(report['files'])=={key+'dex',key+'vdex'},'文件列表')
    def fs(cmd,w=False):
        p=sp.run(['/usr/sbin/debugfs',*(['-w'] if w else []),'-R',cmd,disk],
                 stdout=sp.PIPE,stderr=sp.PIPE,check=True,env={'LANG':'C'})
        check(len(p.stderr.splitlines())==1,'临时盘读写失败 '+cmd[:26])
        return p.stdout
    listing=fs('ls -p /').decode().splitlines()
    check({s.split('/')[5] for s in listing if s.startswith('/')}=={'.','..','lost+found'},'临时盘非空')
    label=root/'cache.label'
    with label.open('xb') as f:f.write(b'u:object_r:dalvikcache_data_file:s0\0')
    def attrs(p,directory):
        fs('set_inode_field '+p+' mode '+('040771' if directory else '0100644'),True)
        for field in ('uid','gid'):fs('set_inode_field '+p+' '+field+' '+('0' if directory else '1000'),True)
        fs('ea_set -f '+str(label)+' '+p+' security.selinux',True)
        check(fs('ea_get -V '+p+' security.selinux').rstrip(b'\0\n')==label.read_bytes()[:-1],'缓存标签')
    for p in ['/dalvik-cache','/dalvik-cache/arm64']:
        fs('mkdir '+p,True)
        attrs(p,True)
    for n,(length,h) in sorted(report['files'].items()):
        item=source/n
        check(item.is_file() and item.stat().st_size==length and sha(item)==h,'预编译文件')
        temp=root/('media.'+n.split('.')[-1])
        with temp.open('xb') as f:f.write(item.read_bytes())
        path='/dalvik-cache/arm64/'+n
        fs('write '+str(temp)+' '+path,True)
        attrs(path,False)
        check(hashlib.sha256(fs('cat '+path)).hexdigest()==h,'缓存读回')
    # debugfs does not charge project/user quotas. Refresh only our new temporary volume.
    fix=sp.run(['/usr/sbin/e2fsck','-fp',disk],stdout=sp.PIPE,stderr=sp.PIPE,env={'LANG':'C'})
    check(fix.returncode in (0,1),'新建临时盘配额未更新')
    sp.run(['/usr/sbin/e2fsck','-fn',disk],stdout=sp.DEVNULL,stderr=sp.PIPE,check=True)
    return manifest
