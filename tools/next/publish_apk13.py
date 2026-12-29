"""Verify the compatibility viewer against aapt on local project artifacts."""
from pathlib import Path
import os,sys,shutil,subprocess as sp,hashlib,re,json
here=Path(__file__).resolve().parent
base=here.parents[1]
src=here/'series13/apk_check'
sys.path.insert(0,str(src))
sys.path.insert(0,str(here.parent/'ctc115'))
from render import render,manifest,check,sha
from reader import inspect_all
def actual(target):
    aapt=base/'work/sdk/tools/aapt.exe'
    project=base/'SM-G5309W-Lab'
    cases=[]
    for p in [
        project/'Mobile64/APK/WeichiARMv7.apk',
        project/'Mobile64/APK/Weichi64.apk',
        project/'Mobile64/APK/WeichiLab32.apk',
        project/'HW1-Checks/Meter.apk',
        base/'work/fcitx/org.fcitx.fcitx5.android_111.apk',
        base/'work/fcitx/org.fcitx.fcitx5.android_112.apk',
        base/'SM-G5309W-R11.4-Lite-HW1/Apps/Magisk-v31.1.apk',
        base/'work/interface/v09/probe.apk'
    ]:
        r=inspect_all([p])
        text=sp.check_output([aapt,'dump','badging',p],stderr=sp.PIPE).decode(errors='replace')
        def value(pattern):return re.search(pattern,text,re.M).group(1)
        abi=re.search('^native-code:(.*)',text,re.M)
        reference=[value("^package: name='([^']+)'"),int(value("^sdkVersion:'([0-9]+)'")),
                   int(value("^targetSdkVersion:'([0-9]+)'")),sorted(re.findall("'([^']+)'",abi.group(1))) if abi else []]
        check(reference==[r['package'],r['min_sdk'],r['target_sdk'],sorted(r['libraries'])],(p.name,reference))
        cases.append(dict(path=Path(os.path.relpath(p,target)).as_posix(),sha256=sha(p),aapt=reference,result=r))
    return {'tool_sha256':sha(aapt),'command':'aapt dump badging','cases':cases}
def verify(d):
    sp.run([sys.executable,'-IB','-X','utf8','self_test.py'],cwd=d,check=True)
    sp.run([sys.executable,'-IB','-X','utf8','inspect_apk.py','--check-gui',
        *[base/'SM-G5309W-Lab/Mobile64/APK'/n for n in ['Weichi64.apk','WeichiARMv7.apk','WeichiLab32.apk']],
        base/'work/fcitx/org.fcitx.fcitx5.android_111.apk',base/'work/fcitx/org.fcitx.fcitx5.android_112.apk',
        base/'SM-G5309W-Lab/HW1-Checks/Meter.apk'],check=True,cwd=d)
def prepare(d):
    if d.exists():raise RuntimeError('use a new output directory')
    dst=base/'SM-G5309W-Lab/APK-Check-13'
    result=actual(dst)
    d.mkdir()
    for n in ['inspect_apk.py','reader.py','self_test.py']:shutil.copyfile(src/n,d/n)
    (d/'launch.cmd').write_bytes(b'@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\nif "%~1"=="" (\r\n  python -IB -X utf8 inspect_apk.py\r\n) else (\r\n  python -IB -X utf8 inspect_apk.py "%~f1"\r\n)\r\nif errorlevel 1 pause\r\n')
    e=d/'Evidence';e.mkdir()
    (e/'aapt.json').write_text(json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    lines=[]
    for item in result['cases']:
        row=item['result']
        if row['package']=='org.ctclab.interfacecheck':continue
        name=Path(item['path']).name.replace('org.fcitx.fcitx5.android_','小企鹅 ')
        actual_libs=', '.join(sorted(row['libraries'])) or '无标准原生库'
        lines.append('| '+' | '.join([name,str(row['min_sdk']),actual_libs,row['targets']['phone']['text']])+' |')
    md=(src/'guide.md').read_text(encoding='utf8').replace('@@TABLE@@','\n'.join(lines))
    (d/'使用说明.md').write_text(md,encoding='utf8')
    (d/'SHA256SUMS.txt').touch()
    render(md,d/'使用说明.html','离线读取 APK，不会在电脑或手机上安装、运行或上传所选应用。',[('真机系统','Android 11'),('实机 API','30'),('应用架构','32 位 ARM'),('样本对照','8 / 8')],'SM-G5309W   /   APK   /   LOCAL')
    manifest(d)
    sp.run([sys.executable,'-IB','-X','utf8',src/'self_test.py'],check=True)
    print('PASS stage',sha(d/'SHA256SUMS.txt'))
if __name__=='__main__':
    d=Path(sys.argv[2]).absolute()
    if sys.argv[1]=='stage':prepare(d)
    elif sys.argv[1]=='publish':
        target=base/'SM-G5309W-Lab/APK-Check-13'
        check(not target.exists(),'already published')
        shutil.copytree(d,target)
        verify(target)
        print('PASS',sha(target/'SHA256SUMS.txt'))

