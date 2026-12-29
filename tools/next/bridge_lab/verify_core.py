#!/usr/bin/env python3
"""Portable, read-only integrity and consistency checks. No VM, network, USB or ADB."""
from pathlib import Path,PurePosixPath
import hashlib,sys,os,gzip,struct,re
home=Path(__file__).resolve().parent
ref=home.parent/'Native64-12L'
fingerprint='49026c906fe1b38ca607ce9c2d6364f36272dc299b76582f790fa032f92b7da4'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(b,msg):
    if not b:raise ValueError(msg)
def audit_files(h,expected=None):
    m=h/'SHA256SUMS.txt'
    require(h.resolve()==h and m.is_file() and not m.is_symlink() and (not expected or digest(m)==expected),h.name)
    hashes={}
    for line in m.read_text(encoding='utf8').splitlines():
        v,s=line.split('  ',1)
        require(s and s not in hashes and not s.startswith('/') and not set(s)&set('\\:\0') and
                not set(s.split('/'))&{'','.','..'} and PurePosixPath(s).as_posix()==s and re.fullmatch('[a-f0-9]{64}',v),s)
        f=h/s
        require(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(h) and digest(f)==v,s)
        require(f.suffix.lower() not in {'.zip','.img','.tar','.md5','.pem','.p12','.key','.keystore','.pyc','.jks'},s)
        hashes[s]=v
    return hashes
require(ref.is_dir() and not ref.is_symlink(),'保留同目录下的 Native64-12L')
previous=audit_files(ref,fingerprint)
require(previous['verify.py']=='d6275b6ce7a642af7281ccffc63de98059bcea6c9fe623d629506fbe06652aae' and
    previous['replay.py']=='35e5f84ee58a8046cf659e38d90ccdbbcea88c65131cc136401632451fbe7f75','R8 文件')
sys.path[:0]=[str(home/'Source'),str(ref/'Source'),str(ref)]
import verify as old
from vendor_lab.proof import check,read,sha
from legacy_lab import checks,syscalls
from bridge_lab import cases,overlay,build
from bridge_lab.start import modes,route_apks,boot,system,module_images,fixed,session_apks
from settings_lab import fix
from bridge_lab.check import levels
def files():
    m=audit_files(home)
    check({'verify_core.py','replay.py','Source/bridge_lab/check.py','Source/bridge_lab/start.py',
        'VirtOnly/disk03/patch.delta','VirtOnly/initramfs.gz','VirtOnly/modules.gz','VirtOnly/kernel.gz',
        'BoardOnly/kernel-aarch64.gz','Kernel/statx.diff','Kernel/async.diff','Source/monitor_init.py'}<=set(m),'必要文件')
    return len(m)
def kernels():
    k=home/'Kernel'
    expected={**build.patches,**build.ipc}
    for name,v in expected.items():check(sha(k/name)==v,name)
    table={key:{str(i):entry for i,entry in calls.items()} for key,calls in syscalls.tables.items()}
    table['compat_sys_call_table']['397']='sys_statx'
    table['sys_call_table']['291']='sys_statx'
    drivers=None
    for kind,cfg,path,h in [
        ('board','board','BoardOnly/kernel-aarch64.gz','a2d1f18299f80953e844e5c326bdb7ed6d9e7599269c69618f2e9bca53db4e17'),
        ('media','ion','VirtOnly/kernel.gz','fddcb3ecb80deef8c5e21baa6ee7e0af69e6b971e5f90613878c988c7abfaf5d')]:
        b=read(k/(kind+'-build.json'))
        s=read(k/(kind+'-dispatch.json'))
        src=read(ref/'Kernel'/(kind+'.json'))
        check(b['delta']=={**src['delta'],**expected},'补丁组合')
        check(sha(k/(cfg+'.config'))==sha(ref/'Kernel'/(cfg+'.config'))==b['build']['.config'],'配置')
        check(h==sha(home/path)==b['build']['arch/arm64/boot/Image.gz']==s['sha256']['Image.gz'],'压缩内核')
        data=gzip.decompress((home/path).read_bytes())
        check(data[56:60]==b'ARM\x64' and hashlib.sha256(data).hexdigest()==b['build']['arch/arm64/boot/Image']==s['sha256']['Image'],'裸内核')
        check(b['build']['vmlinux']==s['sha256']['vmlinux'] and s['dispatch']==table,'调用表')
        repeat=read(home/'Evidence/Kernels'/(kind+'-repeat.json'))
        check(repeat['artifacts']=={**b['build'],'System.map':s['sha256']['System.map']} and
              repeat['build']==sha(k/(kind+'-build.json')) and repeat['dispatch']==sha(k/(kind+'-dispatch.json')),'独立编译一致')
        if kind=='board':
            drivers=s['drivers']
            check(s['excluded']==['vfb_init'] and len(drivers)==9 and 'ctc_slot_probe' in drivers and
                'msm_vidc_init' in drivers and 'msm_sensor_driver_init' in drivers,'板级配置')
            check(sha(k/'board.json')==sha(k/'board-build.json'),'板级校验输入')
        else:
            check(s['excluded']==drivers and s['drivers']==['vfb_init'] and s['sha256']['Image']==overlay.ipc_kernel,'虚拟配置')
    check((home/'Evidence/Kernels/binder.txt').read_text().strip()=='BINDER_ACCOUNT cases=900 flagged=256 reset=900 PASS','流控模型')
    old.board(home)
    for key in ('board','cases','wire','layout','abi'):
        a=read(home/'Evidence/Board'/(key+'.json'));b=read(ref/'Evidence/Board'/(key+'.json'))
        if key=='board':
            check(a['elf_sha256'][0]==b['elf_sha256'][0],'对照')
            b['elf_sha256'][1]=a['elf_sha256'][1]
        check(a==b,'与上一版接口一致 '+key)
    print('两套内核的独立复编记录、14 个系统调用入口和 900 组状态测试通过。')
def probes():
    p=home/'Evidence/ABI';v=home/'VirtOnly'
    for label,archive,ipc,h in [
        ('stat',None,False,'416e83121b69cca1546dbe8a70ff2b9557ab658fd6f28fac2220b81f0afd399c'),
        ('both','initramfs.gz',True,'350ec1ad1c2e1fa1bee71cb7aad43a47843c834de5f3f15d86d2e191761196e7'),
        ('modules','modules.gz',True,'e9bd9ec5510cc712669c70bb17b9d8b786a84e0879ba790deb1c69e25472e832')]:
        f=p/label;c=read(f/'config.json');m=read(f/'passes.json')
        check(c['boot']==h and c['kernel']==(overlay.ipc_kernel if ipc else overlay.kernel) and
            c['system']==checks.ion_system and m['config']==sha(f/'config.json') and m['excerpt']==sha(f/'excerpt.txt'),label)
        if archive:check(sha(v/archive)==h,'探针')
        log=(f/'excerpt.txt').read_text(encoding='utf8')
        check(cases.verify_probe(log,ipc)==m['stats'],'计数')
    check(sha(p/'both/excerpt.txt')==sha(p/'modules/excerpt.txt'),'驱动元数据测试未改变其余输出')
    raw=(p/'modules/details.txt').read_text(encoding='utf8')
    check(cases.inspect(raw)==raw,'驱动列表')
    print('两种位宽共 2048 次 statx 字段对照、12 个错误返回、普通 Binder 通信和 8 个旧模块表通过。')
def delta(path,parent,goal):
    m=read(path/'trial.json')
    d=path/'patch.delta'
    check(m['parent']==system and m['init']==boot and m['system']==goal and m['direct_parent']==parent and
          sha(d)==m['patch'] and 0<m['blocks']<=96,'增量 '+path.name)
    old.validate_delta(d,m['blocks'])
    return m
def images():
    v=home/'VirtOnly'
    for label,goal in [('disk01',overlay.early),('disk02',overlay.missing),('disk03',overlay.base)]:
        p=v/label
        m=delta(p,checks.ion_system,goal);q=read(p/'audit.json')
        check(q['labels']==4265 and q['links']==602 and q['apk_retained']==115 and q['unchanged']==3247 and q['check_fs'],'文件范围')
        check(q['base']==checks.ion_system and q['system']==goal and len(q['retained'])==4 and q['removed']==m['removed'] and
              len(m['removed'])==2 and q['edited']==['/system/etc/ctc-postboot.sh'] and m['edits'][0]['new']==sha(p/'ctc-postboot.sh'),'改动')
        if label=='disk03':
            name='surround_sound_configuration_5_0.xml'
            check(q['added']==['/system/vendor/etc/'+name] and sha(p/name)=='327f45d1e95082b88cf6d2974bcc640e96aefbc14598863b1594b3a093c2ee28' and
                  m['free_kib']==2428 and m['original_free_kib']==2408,'音频配置')
        else:check(not q.get('added') and m['free_kib']==2432,'旧对照')
    for name,goal in [('normal',modes['normal']),('middle',modes['middle']),('light',modes['light'])]:
        p=v/'variants02'
        m=delta(p/name,overlay.base,goal)
        check(m['levels_mib']==levels[name] and m['post']==sha(p/'ctc-postboot.sh'),'分档')
        if name=='normal':check(len(m['edits'])==1 and m['lmkd']==read(v/'variants02/middle/trial.json')['edits'][1]['old'],'默认')
        else:
            base=home/'Source/Middle' if name=='middle' else ref/'Source/Cache'
            check(len(m['edits'])==2 and m['edits'][1]['file']=='/system/bin/lmkd' and m['edits'][1]['new']==m['lmkd']==read(base/'hashes.json')['bin/lmkd'],'缓存档')
    delta(v/'variants01/middle',overlay.early,'ef3ab81e611941285f98f00f1ca03190a65bd67bb7c969c7ffbc32eb0035089d')
    apk=read(home/'Source/bridge_lab/audio/route.json')
    check(sha(v/'Route.apk')==route_apks['Route.apk']==apk['Route.apk'] and
          all(sha(home/'Source/bridge_lab/audio'/n)==apk[n] for n in ('Route.java','AndroidManifest.xml')),'音频试验')
    print('音频配置、精简范围、三组内存参数和差分区块通过。')
    sensors=v/'Sensors'
    for mode,expected in module_images.items():
        folder=sensors/mode
        report=read(folder/'audit.json')
        data=delta(folder,overlay.base,expected)
        check(report['system']==expected and report['before']['files']==3249 and report['after']['files']==3250,'模块盘')
        check(data['edits'][0]['new']==read(home/'Source/driver_lab/hashes.json')['ctc-hal'] and
              data['edits'][1]['new']==sha(sensors/'ctc-postboot.sh') and data['edits'][1]['file']=='/system/etc/ctc-postboot.sh','模块检查')
        check(len(data['edits'])==(3 if mode=='select' else 2) and report['after']['paths']==(4267 if mode=='alias' else 4266),'文件清单')
        check(report.get('alias')==({'/system/vendor/lib/hw/sensors.vendor.ctcvirt.so':'sensors.vendor.msm8916.so'} if mode=='alias' else None),'模块链接')
    p=v/'Settings'
    conf=read(p/'signatures.json')
    check(fix.digest(gzip.decompress((p/'settings.gz').read_bytes()))==fix.new and read(p/'systems.json')==fixed,'设置服务')
    for n,h in [('09',fix.new),('10',fix.old),('11',fix.new)]:
        row=conf['inputs'][n]
        check(row['apk']==h==read(home/'Evidence/Settings'/('apk'+n+'.json'))[fix.name] and row['verified'] and row['v3']
              and row['cert']==conf['inputs']['10']['cert'],'复编与开发证书')
    check(conf['inputs']['09']==conf['inputs']['11'] and conf['inputs']['09']['build']['patch']==sha(home/'Source/settings_lab/provider.diff')
        and conf['contents']['unchanged']==32 and conf['contents']['size']==fix.length,'修复一致性')
    check(read(home/'Evidence/Settings/original.json')['counts']['selected_shared']=={fix.path:0},'无共享块')
    for mode,expected in fixed.items():
        rec=read(p/(mode+'.json'))
        check(rec['system']==expected and rec['base']=={**modes,**module_images}[mode] and rec['old']==fix.old and
              rec['apk']==fix.new and rec['offset_block']==299746 and rec['bytes']==fix.length and rec['init']==boot and rec['parent']==system,'设置服务增量')
    meta=read(home/'Source/Sessions/route.json')
    check(sha(p/'Route.apk')==meta['Route.apk']==session_apks['Route.apk'] and sha(home/'Source/Sessions/Route.java')==meta['Route.java'],'游标测试')
    failure=home/'Evidence/Settings/failed'
    oldlog=read(failure/'boot.json')
    check(oldlog['rc'] and not oldlog['finished'] and oldlog['fatal']==3 and
          read(failure/'config.json')['system']==module_images['plain'],'失败对照')
    trace=(failure/'stack.txt').read_text(encoding='utf8')
    check('connection pool has been closed' in trace and 'LineageSettingsProvider.lookupSingleValue' in trace and
          'PhoneWindowManager.updateSettings' in trace,'异常栈')
    print('驱动选择、设置服务的三次构建记录和一轮失败记录通过核验。')
def reports(complete=True):
    e=home/'Evidence'
    names=cases.runs if complete else cases.preliminary
    rows=cases.summary(e,names)
    if complete:check(read(e/'summary.json')==rows and read(e/'runs.json')=={n:list(v) for n,v in names.items()},'汇总')
    check(rows['apps01']['events']['binder_16']==281 and not rows['apps02']['events']['binder_16'],'对照')
    print('音量曲线对照通过。两种位宽各四类音量，从无有效档位恢复到逐档可用。')
    for name,z in rows.items():
        if 'retained' in z:
            print(name,'切回原进程',z['retained'],'/ 12，安装后换出',z['after_install']['pswpout'],'页')
def main(complete=True):
    n=files()
    kernels();probes();images();reports(complete)
    print('只读核验结束，共',n,'个文件。未连接手机。')
if __name__=='__main__':main()

