"""Format only freshly allocated regular files in a new virtual guest's private memory directory."""
from pathlib import Path
import subprocess as sp,stat,os
def blank_disk(work,name,size,quota=True):
    if not(work.parent==Path('/dev/shm') and work==work.resolve() and work.is_dir()
           and work.stat().st_uid==os.getuid() and stat.S_IMODE(work.stat().st_mode)==0o700
           and (name,size) in (('data',3072),('cache',256))):
        raise RuntimeError('临时盘目录或类型无效')
    blank=work/(name+'.ext4')
    with blank.open('xb') as f:f.truncate(size<<20)
    use=quota and name=='data'
    features='^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file'
    if use:features+=',project,quota'
    flags=['-E','quotatype=usrquota:grpquota:prjquota'] if use else []
    sp.run(['/usr/sbin/mke2fs','-q','-F','-t','ext4','-L',name,'-b','4096','-I','256','-m','0','-O',features,*flags,blank],
           capture_output=True,check=True)
    ctx={'data':'system_data_root_file','cache':'cache_file'}[name]
    attr=work/(name+'.xattr')
    with attr.open('xb') as f:f.write(('u:object_r:'+ctx+':s0\0').encode())
    def command(cmd,writing=False):
        p=sp.run(['/usr/sbin/debugfs',*(['-w'] if writing else []),'-R',cmd,blank],env={'LANG':'C'},capture_output=True,check=True)
        if len(p.stderr.splitlines())!=1:raise RuntimeError('临时磁盘格式异常')
        return p.stdout
    command('ea_set -f '+str(attr)+' / security.selinux',True)
    if command('ea_get -V / security.selinux').rstrip(b'\0\n')!=attr.read_bytes().rstrip(b'\0'):
        raise RuntimeError('临时盘标签读取失败')
    if use:
        info=command('stats')
        if any(k not in info for k in (b'Project quota inode:',b'Group quota inode:',b'User quota inode:')):
            raise RuntimeError('临时盘项目配额没有生效')
    return blank

