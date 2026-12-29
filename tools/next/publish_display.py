"""Assemble the isolated ARM64 viewer, build recipe and actual acceptance evidence."""
from pathlib import Path
import sys,json,shutil,os,subprocess as sp
here=Path(__file__).resolve().parent
src=here/'display_lab'
home=here.parents[1]
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,manifest,sha,check
def put(f,t):
    check(f.is_file() and not t.exists(),str(f))
    t.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(f,t)
    check(sha(f)==sha(t),str(t))
def take(d,lab):
    d.mkdir()
    x=lab/'display64'
    s=d/'Source'
    for n in ['viewer','guest','backend','install','bridge','frame','smoke','check_ui','verify_lab']:
        put(src/(n+'.py'),d/(n+'.py'))
    for n in ['desktop_kernel.py','desktop.sh','reproduce.py','system.py','props.py']:
        put(src/n,s/n)
    for n in ['make_android_lab.py','run_android_lab.py','build_display64.sh']:
        put(here/n,s/n)
    for n in ['raw_ext4.py','bootimage.py']:
        put(here.parent/n,s/n)
    for n in ['Image.gz','desktop.delta','guest.json']:
        put(x/'ui04/ARM64-View'/n,d/n)
    for n in ['ashmem.patch','board-source-hashes.json','board.patch','config','guest64.json','virtual-panel.patch']:
        put(lab/'guest64a/recipe'/n,s/'recipe'/n)
    for n in ['COPYING','LICENSES/preferred/GPL-2.0','LICENSES/exceptions/Linux-syscall-note']:
        put(lab/'guest64a/tree'/n,s/n)
    put(lab.parents[3]/'usr/share/common-licenses/Apache-2.0',s/'LICENSES/Apache-2.0')
    for n in ['commands','buildinfo']:
        put(x/'meta01'/n,s/'rules'/n)
    e=d/'Evidence'
    for f,n in [('regen01/rebuilt.json','partitions.json'),('rebuild01/report.json','kernel.json'),('r3-04/manifest.json','system.json'),
                ('run09/interactive.png','before.png'),('run09/last.png','maximum.png'),('run10/last.png','setup.png'),
                ('run09/desktop.xml','desktop.xml'),('run09/resolution.txt','resolution.txt')]:
        put(x/f,e/n)
    parts=json.loads((e/'partitions.json').read_bytes())
    for file,h in parts['inputs'].items():
        check(h==sha(x/'regen01'/file),file)
        put(x/'regen01'/file,s/'inputs'/('a53-product' if file.startswith('out/') else 'los19')/file)
    for file,rec in parts['files'].items():
        p='a53-product/out/target/product/ctcvirt64/system/'+file
        check(sha(lab/p)==rec['source'],p)
        put(lab/p,s/'inputs'/p)
    (s/'说明.txt').write_text('Linux 内核与修改按 GPL-2.0-only 提供，系统调用例外见 LICENSES。相邻 ARM64/Source 保留完整 Linux 6.18.71 源码。Android 编译工具和配置来自 Android Open Source Project 与 LineageOS 的本地实验树，保留原有声明及 Apache-2.0 文本。inputs 只用于重建虚拟系统的四组属性。\n',encoding='utf8')
    for key,file in [('calculator','09'),('setup','10'),('single','07'),('multi','08')]:
        put(lab/'logs'/('gpu-run'+file+'.log'),e/(key+'.log'))
        con=(x/('run'+file)/'console.log').read_bytes()
        check(b'Mismatched fingerprints' not in con and b'FATAL EXCEPTION' not in con and b'CTC_DESKTOP_EXIT=0' in con,key)
        markers=[q for q in con.decode(errors='replace').splitlines() if q.startswith(('CTC_DESKTOP','CTC_BOOT','CTC_LAB_PROBE'))]
        (e/(key+'-events.txt')).write_text('\n'.join(markers)+'\n',encoding='utf8')
    input_lines=[k for k in (x/'run09/desktop-input.txt').read_text(errors='replace').splitlines() if any(a in k for a in ['Vendor_0627_Product_0003.idc','DeviceType: TOUCH_SCREEN','QEMU Virtio Tablet','Touch Input Mapper','Virtual-1'])]
    (e/'tablet.txt').write_text('\n'.join(input_lines)+'\n',encoding='utf8')
    (d/'launch.cmd').write_bytes(b'@echo off\r\ncd /d "%~dp0"\r\npython -IB -X utf8 viewer.py\r\nif errorlevel 1 pause\r\n')
    manifest(d)
    print('staged',len(list(d.rglob('*'))),'files and dirs',sha(d/'SHA256SUMS.txt'))
def test(d):
    for py in [['verify_lab.py'],['viewer.py','--check','Evidence/committed.png'],['check_ui.py','--gui']]:
        sp.run([sys.executable,'-IB','-X','utf8',*py],check=True,cwd=d)
def finalize(d,ime,report):
    for n in ['initial.png','language.png','candidate.png','committed.png','states.json']:
        put(ime/n,d/'Evidence'/n)
    put(report,d/'Evidence/replay.json')
    put(src/'view_guide.md',d/'使用说明.md')
    md=(d/'使用说明.md').read_text(encoding='utf8')
    render(md,d/'使用说明.html','电脑上的离线实验。手机仍运行 Android 11，实验镜像不能刷入手机。',[('虚拟 CPU','4 × Cortex-A53'),('Android','12L · API 32'),('运行内存','1 GiB'),('逻辑分辨率','540 × 960')],'SM-G5309W   /   ARM64   /   VIEW 03')
    page=d/'使用说明.html'
    page.write_text(page.read_text(encoding='utf8').replace('</style>','article img{max-width:min(100%,320px);height:auto;border-radius:12px;vertical-align:top;margin:4px 8px 4px 0} </style>'),encoding='utf8')
    manifest(d)
    test(d)
    print('PASS candidate',sha(d/'SHA256SUMS.txt'))
if __name__=='__main__':
    opt=sys.argv[1]
    d=Path(sys.argv[2]).absolute()
    if opt=='stage':take(d,Path(sys.argv[3]))
    elif opt=='finalize':finalize(d,Path(sys.argv[3]),Path(sys.argv[4]))
    elif opt=='publish':
        target=home/'SM-G5309W-Lab/ARM64-View'
        check(not target.exists(),'already published')
        test(d)
        shutil.copytree(d,target)
        test(target)
        print('PASS ARM64-View',sha(target/'SHA256SUMS.txt'))
    else:raise SystemExit('stage | finalize | publish')
