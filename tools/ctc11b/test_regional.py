"""Exercise regional initialization with empty and pre-existing preferences."""
import re,os,subprocess,tempfile,pathlib
H=pathlib.Path(__file__).resolve().parent
src=(H/'ctc-regional.sh').read_text()
expected=dict(captive_portal_http_url='http://connect.rom.miui.com/generate_204',
              captive_portal_https_url='https://connect.rom.miui.com/generate_204',
              captive_portal_fallback_url='http://connectivitycheck.platform.hicloud.com/generate_204',
              captive_portal_other_fallback_urls='https://connectivitycheck.platform.hicloud.com/generate_204',
              ntp_server='ntp.aliyun.com',ctc_regional_defaults='1')
with tempfile.TemporaryDirectory() as td:
    w=pathlib.Path(td)
    src=src.replace('PATH=/system/bin:/system/xbin','PATH=/usr/bin:/bin').replace('/system/bin/settings','sh ./settings').replace('/system/bin/log','true')
    (w/"settings").write_text("""#!/bin/sh
test "$2" = global || exit 3
if test "$1" = get; then
    if test -e "$3"; then cat "$3"; else echo null; fi
elif test "$1" = put; then
    if test "$3" = "$BLOCK"; then exit 1; fi
    printf '%s' "$4" > "$3"
else exit 4; fi
""")
    def invoke(block=""):return subprocess.run(["sh","-c",src],cwd=w,env=dict(os.environ,BLOCK=block)).returncode
    def vals():return {p.name:p.read_text() for p in w.iterdir() if p.name!='settings'}
    assert invoke("captive_portal_https_url")==3
    assert list(vals())==["captive_portal_http_url"]
    assert invoke()==0 and vals()==expected
    (w/'ntp_server').write_text('ntp.test.invalid')
    (w/'captive_portal_https_url').unlink()
    modified=vals()
    assert invoke()==0 and vals()==modified
    (w/'ctc_regional_defaults').unlink()
    assert invoke()==0 and vals()==dict(expected,ntp_server='ntp.test.invalid')
    print("PASS partial failure, resume, new data, user modifications retained, explicit existing NTP.")
