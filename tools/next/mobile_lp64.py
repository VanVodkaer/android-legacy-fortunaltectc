"""Local SM-G5309W test. Runs only checked, fixed offline binaries as shell.
Does not access the boot loader, network, accounts, application data or camera.
"""
from pathlib import Path
import time,json,secrets,sys,hashlib,subprocess,re,datetime


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from check_phone import Phone,ROOT,filehash
from bootimage import require
d=ROOT/'work/mobile64'
images={'busybox':'c162688974b9c56ecc9cfaaba2310f545a0bccca75752f5d84b79b6420f1d70b',
    'lp64':'6fc527e1cdebea4dddc769a10ef7ffce6fcaec474375fea3f90b341409f118f2',
    'qemu-aarch64-static':'5335193cb9998775c4ed532d128f14b057ccf4d10b0c26227efa16e79d5825e4'}
p=Phone(_ctc_serial());sh=p.shell
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def main(tag):
    require(re.fullmatch(r'[a-z0-9-]{2,24}',tag),'label')
    out=d/('lab-'+tag+'.json')
    require(not out.exists(),'already tested')
    p.identified()
    require(p.raw('get-state')=='device' and sh('getprop ro.ctc.revision')=='11.4-Lite' and
        sh('getprop sys.boot_completed')=='1' and sh('id -u')=='2000','normal ADB')
    require(sh('uname -m')=='armv7l' and sh('getprop ro.product.cpu.abilist')=='armeabi-v7a,armeabi','host')
    require(100<int(sh('cat /sys/class/power_supply/battery/temp'))<380,'battery temperature')
    require(sh('readlink -f /data/local/tmp')=='/data/local/tmp','tmp')
    meta=dict(utc=stamp(),host='armv7l',platform='SM-G5309W',revision='11.4-Lite',shell=2000,software=True,sha256=images,cases=[])
    start_id=sh('cat /proc/sys/kernel/random/boot_id')
    for n,h in images.items():
        src=d/n;ex=src.read_bytes()[:28]
        fmt=(1,40) if n.startswith('qemu') else (2,183)
        require((ex[4],ex[18])==fmt and ex[:4]==b'\x7fELF' and filehash(src)==h,'ELF and SHA')
    t='/data/local/tmp/ctc-a64-'+secrets.token_hex(8)
    sh('mkdir -m 700 '+t)
    staged=[]
    def run(cmd,contains):
        before=time.monotonic()
        response=sh('cd '+t+' && (ulimit -c 0 && ulimit -v 262144 && ulimit -t 16 && toybox timeout -k 2 18 ./qemu-aarch64-static '+cmd+')',28)
        case=dict(args=cmd,result=response,ms=round((time.monotonic()-before)*1000))
        meta['cases'].append(case)
        print(case['ms'],cmd,response[:215],flush=True)
        require(contains in response,'guest execution')
    try:
        for n,h in images.items():
            x=t+'/'+n
            staged.append(x)
            p.raw('push',str(d/n),x,timeout=60)
            require(sh('sha256sum '+x).split()[0]==h,'wire integrity')
            # QEMU's loader requires an executable file, even on a guest of
            # another ABI. These files are owned and used only by adb shell.
            sh('chmod 700 '+x)
        run('--version','8.2.2')
        opt='-cpu cortex-a53 -R 112M '
        run(opt+'./lp64','MOBILE_CTC_LP64_OK')
        run(opt+'./busybox uname -m','aarch64')
        run(opt+'./busybox sha256sum ./lp64',images['lp64'])
        run(opt+"./busybox awk 'BEGIN {for (i=0;i<2048;i++) s+=i; print s}'",'2096128')
        meta['passed']=True
    finally:
        require(sh('readlink -f '+t)==t and sh('id -u')=='2000','scope')
        for path in staged:sh('rm -f '+path)
        sh('rmdir '+t)
        meta['cleared']=not p.exists(t)
        meta['same_boot']=sh('cat /proc/sys/kernel/random/boot_id')==start_id
        out.write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main(*sys.argv[1:])

