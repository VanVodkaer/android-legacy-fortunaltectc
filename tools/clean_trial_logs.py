"""Remove this port's hash-verified diagnostic logs after normal boot is restored."""
import sys,re,json
from check_phone import Phone,ROOT,filehash
from flash_boot_test import check,now
from bootimage import require,sha256,W
from commit_recovery import readback


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev


def clean(commit):
    p=Phone(_ctc_serial())
    check(p)
    require(p.raw("get-state")=="recovery" and
        p.sha("/sbin/recovery")=="fd04436b8bc82ddae19d695eea0e114e2268ce324aa31afcf47399093fbb13d5","CWM only")
    boot=(W/"boot.img").read_bytes()
    if commit:
        require(p.shell(readback(16,boot))==sha256(boot),"BOOT must be restored before removing markers")
    labels=set(re.findall(r" diagnostic-([a-z]{1,5})\.img ",(ROOT/"logs/boot-tests.txt").read_text()))
    mounts=p.shell("cat /proc/mounts").splitlines()
    report={"time":now(),"checked":0,"matched":0,"removed":0,"skipped":[]}
    for path,mp,num,pattern in [
        ("/cache","cache",25,r"ctc-(?:early|prior)-([a-z]{1,5})\.log|ctc-trial-([a-z]{1,5})"),
        ("/data/local/tmp","data",27,r"ctc-(?:probe|stage)-([a-z]{1,5})\.txt|ctc-(?:test|display|settings|wake)-([a-z]{1,5})\.png")]:
        prefix=f"/dev/block/mmcblk0p{num} /{mp} ext4 rw,"
        require(any(l.startswith(prefix) for l in mounts),"mount "+mp)
        require(p.shell("busybox readlink -f "+path)==path,"alias")
        names=p.shell("busybox ls -1 "+path+" | busybox grep '^ctc-' || true").splitlines()
        for name in names:
            match=re.fullmatch(pattern,name)
            if not match or (match[1] or match[2]) not in labels:continue
            f=path+"/"+name
            report["checked"]+=1
            local=ROOT/"logs"/name
            if name.startswith("ctc-trial-"):
                expect=sha256(b"CTC Android trial\n")
            elif local.is_file():
                expect=filehash(local)
            else:
                report["skipped"].append(name)
                continue
            cmd=(f'test -f {f} && test ! -L {f} && '
                 f'test "$(busybox readlink -f {f})" = {f} && '
                 f'test "$(busybox sha256sum {f} | busybox cut -c1-64)" = {expect}')
            action=f"busybox rm -f {f} && test ! -e {f} && " if commit else ""
            result=p.shell(f"if {cmd}; then {action}echo matched; else echo skipped; fi")
            if result=="matched":
                report["matched"]+=1
                if commit:report["removed"]+=1
            else:report["skipped"].append(name)
    if commit:
        p.shell("busybox sync")
        (ROOT/"logs/cleanup-trial.json").write_text(json.dumps(report,indent=2))
    print(report)
if __name__=="__main__":
    require(sys.argv[1:] in ([],["--remove-verified"]),"syntax")
    clean(bool(sys.argv[1:]))
