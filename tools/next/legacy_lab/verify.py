#!/usr/bin/env python3
"""Portable, read-only checks for the 3.10 / 12L experiment. No ADB or VM launch."""
from pathlib import Path,PurePosixPath
import struct,gzip,sys,os,re,json,hashlib
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home/'Source'))
from vendor_lab.proof import check,sha,read
from legacy_lab import checks,abi_probe,syscalls,score
from legacy_lab.start import appsums,mediasums,system,boot,switch_images,switch_apks
from legacy_lab.rebuild import patches,virtextra
def verify_files(h):
    files=set()
    for line in (h/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        v,s=line.split('  ',1)
        check(s and s not in files and not s.startswith('/') and not set(s)&set('\\:\0') and
              not set(s.split('/')) & {'','.','..'} and PurePosixPath(s).as_posix()==s and re.fullmatch('[a-f0-9]{64}',v),s)
        f=h/s
        check(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(h.resolve()) and sha(f)==v,s)
        files.add(s)
    check({'verify.py','replay.py','VirtOnly/patch.delta','VirtOnly/initramfs.gz','VirtOnly/ion-kernel.gz',
           'BoardOnly/kernel-aarch64.gz','Source/legacy_lab/checks.py','Source/legacy_lab/start.py','Kernel/virt-ion.diff'}<=files,'清单有遗漏')
    check(not any(s.lower().endswith(('.img','.md5','.zip','.tar','.pem','.p12','.key')) for s in files),'存在非实验材料')
    return len(files)
def validate_delta(d,n):
    with d.open('rb') as r:
        check(r.read(8)==b'CTCVM001','差分头')
        last=-1
        for _ in range(n):
            k=struct.unpack('<I',r.read(4))[0]
            check(last<k<358400 and len(r.read(4096))==4096,'差分区块')
            last=k
        check(not r.read(1),'差分尾部')
def system_images(h):
    v=h/'VirtOnly';e=h/'Evidence/System'
    for path,delta,audit,base,goal,blocks,mod in [
        ('trial','patch','system',system,checks.ion_system,788,9),
        ('media','media','media',checks.ion_system,checks.ion_media,9,1)]:
        a=read(v/(path+'.json'))
        f=v/(delta+'.delta')
        check(a['parent']==system and a.get('direct_parent',a['parent'])==base and a['system']==goal and a['init']==boot,'系统盘基线')
        check(a['blocks']==blocks and sha(f)==a['patch'] and a['free_kib']>1024,'差分')
        validate_delta(f,blocks)
        x=read(e/(audit+'.json'))
        check(x['parent']==base and x['final']==goal and x['e2fsck'] and x['after']['files']==3250 and x['before']['files']==3250,'审计')
        check(len(a['edits'])==mod and x['unchanged']==3250-mod and x['edited']==sorted(r['file'] for r in a['edits']),'改动数量')
        check(x['ea_checked']==x['context_count']==4268 and x['symlinks_checked']==602 and
              x['before']['selected_shared']==x['after']['selected_shared']==dict.fromkeys(x['edited'],0),'权限或块共享')
    meta=read(v/'trial.json')
    check(sha(h/'Source/Android/components.diff')==meta['diff'] and sha(h/'Source/Android/ueventd.diff')==meta['ueventd'],'系统改动')
    d={r['file']:r for r in meta['edits']}
    for k in ('first','second'):
        f=read(e/(k+'.json'))
        check(f=={p[8:]:r['new'] for p,r in d.items() if p.endswith('.so') or p.startswith('/system/bin/')},'Android 双编译')
    for apk,vhash in switch_apks.items():check(sha(v/'Apps'/apk)==vhash,apk)
    for tag,parent,target in [('apps',checks.ion_system,checks.cache_system),('media',checks.ion_media,checks.cache_media)]:
        row=read(v/('cache-'+tag+'.json'))
        patch=v/('cache-'+tag+'.delta')
        audit=read(h/'Evidence/Cache'/('audit-'+tag+'.json'))
        check(row['direct_parent']==parent and row['system']==target and row['blocks']==16 and
              row['patch']==sha(patch) and row['tune']['cache_mib']==[144,180],'缓存实验差分')
        check(row['diff']==sha(h/'Source/Cache/components.diff') and row['edits'][0]['new']==read(h/'Source/Cache/hashes.json')['bin/lmkd'],'缓存程序')
        check(audit['parent']==parent and audit['final']==target and audit['edited']==['/system/bin/lmkd'] and
              audit['unchanged']==3249 and audit['context_count']==4268,'缓存对照范围')
        validate_delta(patch,16)
    for index,tag in enumerate(['switch','cache-switch']):
        a=read(v/(tag+'.json'));p=v/(tag+'.delta')
        check(a['system']==switch_images[index] and a['direct_parent']==(checks.cache_system if index else checks.ion_system)
              and a['init']==boot and a['patch']==sha(p) and a['test_script']==sha(h/'Source/Cache/ctc-postboot.sh')
              and len(a['edits'])==1 and a['edits'][0]['file']=='/system/etc/ctc-postboot.sh','切换测试增量')
        validate_delta(p,a['blocks'])
    print('系统盘通过，9 项改动，3241 个普通文件字节相同，4268 项扩展属性一致。')
def kernel(h):
    k=h/'Kernel'
    expected={'board':'ed96f6c98afb0f67460dde9102c306d1fd8dc4b6c38903e108d3e7358f1a8559',
              'media':'41f158da1c9220e8ffd610833c4977184f957f9ed0e8a6cfe1645dc4ea8d3c44',
              'virt':'d4dee2f3c809aed29da1b67c30f021881da28370a7836569a28f7a8b5c3bf2ac'}
    build={}
    for mode in expected:
        m=read(k/(mode+'.json'));b=m['build'];build[mode]=b
        check(sha(k/({'board':'board','virt':'virt','media':'ion'}[mode]+'.config'))==b['.config'],'内核配置')
        check(b['arch/arm64/boot/Image.gz']==expected[mode],mode)
        entries=dict(patches)
        if mode!='board':entries.update(virtextra)
        if mode=='media':entries['virt-ion.diff']='8dff027c3c1957ec29b7e525a130fa50ae6cbd678cbf8e0e39e9417c71181a70'
        check(entries==m['delta'] and all(sha(k/n)==v for n,v in entries.items()),'补丁')
        check(read(h/'Evidence/Kernels'/(mode+'-two.json'))==b,'两次构建')
        p=h/{'board':'BoardOnly/kernel-aarch64.gz','media':'VirtOnly/ion-kernel.gz','virt':'VirtOnly/comparison.gz'}[mode]
        check(sha(p)==expected[mode],p.name)
        r=gzip.decompress(p.read_bytes())
        check(r[56:60]==b'ARM\x64' and hashlib.sha256(r).hexdigest()==b['arch/arm64/boot/Image'],'AArch64')
        cf=set((k/({'board':'board','virt':'virt','media':'ion'}[mode]+'.config')).read_text(encoding='utf8').splitlines())
        required=['ARM64','COMPAT','SECURITY_SELINUX','SECCOMP_FILTER','EXT4_FS_POSIX_ACL','TMPFS_POSIX_ACL','ANDROID_BINDER_IPC']
        if mode=='board':
            required+=['ARCH_MSM8916','MACH_FORTUNA_CTC','FB_MSM_MIPI_HX8389C_QHD_VIDEO_PANEL','CTC_DT_SIMSLOT','ION_MSM']
            check('# CONFIG_FB_VIRTUAL is not set' in cf and 'CONFIG_ARCH_VEXPRESS=y' not in cf,'板级驱动')
        else:
            required+=['VIRTIO_BLK','ARCH_VEXPRESS','FB_VIRTUAL']
            check('# CONFIG_ARCH_MSM is not set' in cf and ('CONFIG_ION=y' in cf)==(mode=='media'),'虚拟机驱动')
        check(all('CONFIG_'+s+'=y' in cf for s in required),mode)
    for variant in ['virt','media']:
        z=read(h/'Evidence/Kernels'/('syscalls-'+variant+'.json'))
        for profile,target in [('board','board'),('virt',variant)]:
            r=z[profile]
            for n in ('vmlinux','Image','Image.gz'):
                check(r['sha256'][n]==build[target][n if n=='vmlinux' else 'arch/arm64/boot/'+n],'ELF 与裸内核')
            check(r['dispatch']==json.loads(json.dumps(syscalls.tables)),'系统调用')
    print('内核通过，板级与两种虚拟配置分开核验，12 个系统调用入口一致。')
def board(h):
    d=h/'Evidence/Board'
    l=read(d/'layout.json');m=read(d/'wire.json');r=read(d/'abi.json')
    check(len(l)==16 and all(not v['differences'] and v['count']==v['matching'] for v in l.values()) and sum(v['count'] for v in l.values())==1055,'结构布局')
    check(set(m)=={'codec','event','fb','ion','mixer'} and all(v['matching_records']==v['records']==256 and
          not v['differing_byte_positions'] and v['arms']['32']['sha256']==v['arms']['64']['sha256'] for v in m.values()),'数据传输')
    check(r['compared']==r['equal']==126 and not r['different'] and set(r['vectors'])=={'isp','mdp'},'相机和显示')
    i=read(d/'board.json')
    check(i['nodes']==893 and i['active_compatible']==352 and i['compiled_arm']==274 and i['compiled_arm64']==276 and
          not i['lost'] and len(i['added'])==2 and i['elf_sha256'][1]==read(h/'Kernel/board.json')['build']['vmlinux'],'设备树')
    c=read(d/'cases.json')
    check(c['base']+c['pin']==1008 and c['arm']['sha256']==c['aarch64']['sha256'] and
          all(c[k]['valid']==64 and c[k]['unavailable']==48 and c[k]['repeated']==2048 for k in ('arm','aarch64')),'双卡')
    print('板级静态与合成测试通过，1055 项布局、1280 条数据和 126 项显示与相机接口。')
def abi(h):
    for name,ion in [('base',False),('ion',True)]:
        d=h/'Evidence/ABI'/name
        b=read(d/'config.json')
        p=read(d/'passed.json')
        check(b['system']==(checks.ion_system if ion else checks.stable) and b['kernel']==(checks.ion_kernel if ion else checks.kernel),'ABI 盘')
        check(p['config']==sha(d/'config.json') and p['excerpt']==sha(d/'excerpt.txt'),'摘录')
        if ion:check(b['boot']==sha(h/'VirtOnly/initramfs.gz'),'ION 探针')
        abi_probe.verify(checks.text(d/'excerpt.txt'),ion)
    print('双 ABI 通过，时钟比对 24576 次，Binder 双向各 128 次，ION 共 16 组，ART 混合运行。')
def reports(h):
    e=h/'Evidence'
    tests=read(e/'runs.json')
    check({'apps','media','welcome','cache-apps','cache-media','switch','cache-switch'}<=tests.keys(),'用例')
    for title,t in tests.items():
        d=e/'Boot'/title
        c=checks.verify_boot(d,t['kind'],t['ion'],t.get('variant'))
        check(c['count']['lmk']==len(c['lmk_adjustments']),'回收统计')
        if c['thresholds_kib']:
            enabled=t.get('variant') in (checks.cache_system,checks.cache_media,switch_images[1],
                                          '5071968dda0c2d4b687201cca7850d007a78d6376872048c3bc89245d9c757c7')
            check(set(c['thresholds_kib'])<=({147456,184320} if enabled else {221184,322560})|{73728,92160,110592,129024},'实际内存档位')
        pc=read(d/'processes.json')
        check(pc['all_kernel']==c['count']['lmk'] and pc['log']==c['sha256'] and pc['cache_unique']==len(set(pc['kernel']+pc['framework'])) and
              len(pc['kernel'])==sum(k>=900 for k in c['lmk_adjustments']),'缓存回收去重')
        if t['kind']=='switch':check(checks.switch_stats(d)==read(d/'visits.json'),'进程保留')
        print(title,'测试通过，回收的缓存进程',pc['cache_unique'],'个。')
    neg=e/'Controls/no-ion'
    c=read(neg/'observations.json')
    check(c['errors']['codec']>0 and c['count']['no_ion']>0 and all('COMPLETE bits='+str(n)+' unavailable=6' in
          checks.text(neg/'codec.txt') for n in (32,64)),'负对照')
    try:checks.codecs(neg)
    except ValueError:pass
    else:raise ValueError('未拦截未完成媒体测试')
    for name in ['switch','cache-switch']:
        bad=e/'Controls'/('interrupted-'+name)
        b=read(bad/'boot.json')
        check(b['rc']==9 and 'codec.txt' in b['missing'] and b['log']==read(bad/'observations.json')['sha256']
              and 'Window still pending for com.android.settings' in checks.text(bad/'switch.txt'),'前台中断条件')
        try:checks.switch_stats(bad)
        except ValueError:pass
        else:raise ValueError('未拦截未完成的应用回访')
    print('负对照通过，已拒绝音视频未完成和两次窗口中断的记录。')
    result=score.summary(e)
    check(result==read(e/'summary.json'),'实验汇总')
    for name in ('switch','cache-switch','repeat-cache-switch','repeat-switch'):
        z=result[name]
        print(name,'切回原进程',z['retained'],'/',z['checks'],'安装后主缺页',z['after_install']['pgmajfault'])
def main():
    n=verify_files(home)
    system_images(home);kernel(home);board(home);abi(home);reports(home)
    print('归档核验完成，'+str(n)+' 个文件。只读检查，不连接手机。')
if __name__=='__main__':main()

