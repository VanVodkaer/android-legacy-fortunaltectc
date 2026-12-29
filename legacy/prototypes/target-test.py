from check_phone import Phone,ROOT
import time,subprocess


def _ctc_serial():
    import os
    import re
    dev = os.environ.get('CTC_ADB_SERIAL', '')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', dev):
        raise RuntimeError('Set CTC_ADB_SERIAL to the exact USB serial of the intended handset')
    return dev

p=Phone(_ctc_serial())
def ready(expect=None):
    p.identified()
    v=p.shell("getprop ro.build.display.id")
    if v=="KTU84P.G5309WZNU1AOE2": return "CWM"
    if v=="KTU84P.G5309WKEU1AOH2" and p.shell("getprop sys.boot_completed")=="1":return "Android"
    return "pending"
def test(args):
    print("Sending",args,flush=True)
    p.raw("reboot",*args)
    t=time.monotonic()
    while time.monotonic()-t<80:
        time.sleep(1.6)
        if time.monotonic()-t<6:continue
        try:
            state=ready()
            if state!="pending":
                print("Result",state,"after",round(time.monotonic()-t,1),"seconds",flush=True)
                return state
        except (RuntimeError,subprocess.TimeoutExpired):pass
    raise SystemExit("No known device")
assert ready()=="CWM"
p.shell("sync")
assert test([])=="Android"
time.sleep(5)
assert ready()=="Android"
test(["restart"])
