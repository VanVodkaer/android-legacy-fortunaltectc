"""Assemble the read-only USB startup status helper on Windows."""
from pathlib import Path
import shutil,hashlib,sys,os,tempfile,json,subprocess as sp
src=Path(__file__).resolve().parent/'startup_lab'
repo=src.parents[2]
sys.path.insert(0,str(src.parents[1]/'ctc115'))
from render import render,manifest,sha,check
def main():
    folder=repo/'SM-G5309W-Lab'
    out=folder/'Boot-Check'
    check(not out.exists(),'existing output')
    sample=repo/'work/r12/starting-state01.json'
    x=json.loads(sample.read_bytes())
    check(x['mode']=='android' and x['completed'] and x['wake']=='Asleep' and x['screen']=='OFF' and x['keys']==x['backlight']==0 and x['current']=='reboot,recovery-test','sample')
    with tempfile.TemporaryDirectory(dir=folder,prefix='preview-boot-') as tmp:
        d=Path(tmp);(d/'Evidence').mkdir()
        shutil.copyfile(sample,d/'Evidence/idle.json')
        for f in ['status.py','window.py','test_status.py']:shutil.copyfile(src/f,d/f)
        (d/'launch.cmd').write_bytes(b'@echo off\r\ncd /d "%~dp0"\r\npython -IB -X utf8 window.py\r\nif errorlevel 1 pause\r\n')
        shutil.copyfile(src/'start_guide.md',d/'使用说明.md')
        result=sp.check_output([sys.executable,'-IB','-X','utf8','test_status.py','--gui'],cwd=d)
        (d/'Evidence/tests.txt').write_bytes(result)
        (d/'SHA256SUMS.txt').touch()
        render((d/'使用说明.md').read_text(encoding='utf8'),d/'使用说明.html',
               '双击 launch.cmd 查看这一次的读数。只读，不自动重启或修改手机。',
               [('适用目标','SM-G5309W'),('手机端安装','无需安装'),('检查方式','手动单次'),('离线场景','29 项')],'SM-G5309W   /   BOOT STATE')
        manifest(d)
        shutil.copytree(d,out)
        check(sha(d/'SHA256SUMS.txt')==sha(out/'SHA256SUMS.txt'),'manifest')
        for row in (out/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
            h,p=row.split('  ',1)
            check(sha(out/p)==h,p)
        print(sha(out/'SHA256SUMS.txt'))
    sp.run([sys.executable,'-IB','-X','utf8','test_status.py','--gui'],cwd=out,check=True)
if __name__=='__main__':main()
