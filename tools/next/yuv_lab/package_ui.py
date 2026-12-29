"""Produce the companion GUI files, using the verified viewer as the base."""
from pathlib import Path
import hashlib,shutil,json
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def build(old,d,src,upgrade):
    def checked(a,b):
        if not a.is_file() or b.exists():raise ValueError(a)
        shutil.copyfile(a,b)
        if sha(a)!=sha(b):raise ValueError(b)
    window=d/'Window'
    window.mkdir()
    if sha(old/'SHA256SUMS.txt')!='e17d561df05050dabed5de32a0eab135fff402d278128157348708bff1d52e8b':raise ValueError('ARM64-View')
    verified={n:h for h,n in [row.split('  ',1) for row in (old/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines()]}
    for n in ('viewer.py','guest.py','backend.py','bridge.py','smoke.py','frame.py','check_ui.py'):
        if sha(old/n)!=verified[n]:raise ValueError(n)
        checked(old/n,window/n)
    def revise(n,a,b):
        p=window/n
        before=p.read_text(encoding='utf8')
        if before.count(a)!=1:raise ValueError((n,a))
        with p.open('w',newline='\n',encoding='utf8') as w:w.write(before.replace(a,b))
    records=json.loads((upgrade/'upgrade.json').read_bytes())
    revise('guest.py','ea2fe04c5cdf056f105b539058236d78a162a504b37042ac272784e9394bf29d',records['metadata'])
    revise('backend.py','from install import ensure,check,base,lab','from install import ensure,check,base,lab,earlier')
    revise('backend.py',"vm=Guest(d,here/'Image.gz'","vm=Guest(d,earlier/'Image.gz'")
    revise('viewer.py','Android 12L   ·   ARM64 离线实验','Android 12L   ·   ARM64 媒体实验')
    revise('viewer.py','ARM64  /  QEMU','ARM64   /   YUV 420')
    checked(src/'install_yuv.py',window/'install.py')
    checked(upgrade/'demo/guest.json',window/'guest.json')
    checked(upgrade/'yuv.delta',window/'yuv.delta')
    (d/'launch.cmd').write_bytes(b'@echo off\r\ncd /d "%~dp0Window"\r\npython -IB -X utf8 viewer.py\r\nif errorlevel 1 pause\r\n')
    print('PASS YUV desktop',records['metadata'])
