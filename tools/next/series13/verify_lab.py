"""Read-only, offline verification of local C and D Android 13 lab artifacts."""
from pathlib import Path
import hashlib,json,re,sys,os
here=Path(__file__).resolve().parent
def verify(ok,why):
    if not ok:raise ValueError(why)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def files(root):
    f=root/'SHA256SUMS.txt'
    verify(f.resolve()==f and f.is_file(),'没有找到校验清单')
    seen=set();size=0
    for line in f.read_text(encoding='utf-8').splitlines():
        h,sep,name=line.partition('  ')
        verify(sep and re.fullmatch('[0-9a-f]{64}',h) and name not in seen,'校验清单格式有误')
        p=root/name
        verify(p.resolve()==p and p.is_relative_to(root) and p.is_file() and not p.is_symlink(),'路径异常 '+name)
        verify(digest(p)==h,'文件与清单不符 '+name)
        seen.add(name);size+=p.stat().st_size
    verify(len(seen)>10,'清单不完整')
    print('已验证',root.name,len(seen),'个文件，共',round(size/1048576,1),'MiB',flush=True)
def test(root):
    rec=json.loads((root/'Data/results.json').read_text(encoding='utf-8'))
    manifest=json.loads((root/'Window/manifest.json').read_text())
    verify(set(rec)==set(map(str,range(19,31))) and set(manifest)=={'system.ext4','vendor.ext4','first.gz','Image'},'测试覆盖范围')
    for n in ('27','28','29','30'):
        r=rec[n]
        for field,name in [('image','vendor.ext4'),('system','system.ext4'),('kernel','Image'),('ramdisk','first.gz')]:
            verify(r[field]==manifest[name][1],'实测镜像版本不匹配 '+n)
        verify(r['boot_completed'] and not r['exceptions'] and not r['anr'] and r['zram'] and not r['panic'],'启动状态 '+n)
        verify(r['storage']['mounted'] and r['storage']['mount_errors']==1 and r['timeout_observed'],'存储启动记录 '+n)
    tests=rec['27']['runtime_probes']
    verify(len(tests)==15 and sum('ok=true' in x for x in tests)==11,'接口记录')
    for bits in (32,64):
        verify(any(('bits=%d native=%d sum=2096128 sdk=33'%(bits,bits)) in t for t in tests),'进程位宽')
        verify(any(('CTC_DRAW_OK bits=%d hw=true'%bits) in t for t in tests),'图形输出')
    for rate,samples in [(48000,144000),(44100,132300)]:
        verify(any('pcm hz='+str(rate) in s and ('frames=%d target=%d'%(samples,samples)) in s for s in tests),'音频帧')
    color=json.loads((root/'Data/fields.json').read_text(encoding='utf-8-sig'))
    verify(color['exact_fields']==6 and len(color['fields'])==6 and sum(x['pixels'] for x in color['fields'])==21600 and
           all(x['exact'] and x['different']==0 and x['expected']==x['observed'] for x in color['fields']),'色卡')
    rgba=json.loads((root/'Data/rgba.json').read_text())['results']
    verify(len(rgba)==3 and all(r==rgba['host'] and r['cases']==1800 and r['reject']==21 for r in rgba.values()),'像素混合测试')
    safety=json.loads((root/'Data/surface.json').read_text())['runs']
    verify(len(safety)==3 and all('roundtrips=384' in v['report'] and 'rejected=398' in v['report'] for v in safety.values()),'图形缓冲区边界')
    matrix=json.loads((root/'Data/requirements.json').read_text())
    verify(matrix['applicable']==7 and matrix['requirements']==286 and not matrix['mismatches'],'内核检查')
    smoke=json.loads((root/'Data/desktop.json').read_text())
    events=[v for _,v in smoke['events']]
    verify(smoke['verify']==100 and smoke['desktopFrames']>0 and smoke['rc']==0 and
           events.index('volume-retry')<events.index('volume-ok')<events.index('interactive')<events.index('pong'),'窗口存储状态和通信')
    print('系统版本、两种位宽、图形、音频、窗口与挂载重试记录一致。')
def run():
    verify(len(sys.argv)==1,'无需参数')
    local=(here/'Data/results.json').exists()
    if local:
        files(here);test(here)
    root=Path('D:/SM-G5309W-Android13-Lab') if os.name=='nt' else Path('/mnt/d/SM-G5309W-Android13-Lab')
    if not local:root=here
    verify(root.resolve()==root and root.is_dir(),'未找到 D 盘镜像目录')
    files(root)
    w=root/'Window'
    mapping=json.loads((w/'manifest.json').read_text())
    for k,(length,_) in mapping.items():verify((root/'Images'/k).stat().st_size==length,'镜像长度')
    if local:
        for f in list(w.glob('*.py'))+[w/'manifest.json']:
            verify(digest(f)==digest(here/'Window'/f.name),'两处启动程序不一致')
    print('校验完成。这里是电脑上的实验环境，不包含手机安装包。')
if __name__=='__main__':
    try:run()
    except Exception as e:print('校验未通过',e);sys.exit(1)

