# SPDX-License-Identifier: Apache-2.0
"""Add read-only instrumentation and a bounded test to a disposable system image."""
from pathlib import Path
from hashlib import sha256
here=Path(__file__).resolve().parent
light='/system/vendor/bin/hw/android.hardware.light@2.0-service.msm8916'
meter='/system/vendor/bin/hw/ctc-led-read'
stats='/system/bin/ctc-gray'
rc='/system/etc/init/ctc-display.rc'
post='/system/etc/ctc-screen.sh'
logfile='/local/tmp/ctc-screen-e1.txt'
def require(test,why):
    if not test:raise ValueError(why)
def setup(fs,artifacts,virtual=False):
    entry=(here/'ctc-display.rc').read_bytes()
    shell=(here/'ctc-screen.sh').read_bytes()
    require(b'\r' not in entry+shell and shell.count(b'screencap')==1 and
        b'screencap | /system/bin/ctc-gray' in shell and b'screencap -p' not in shell,'pipe only')
    if virtual:
        # The guest uses a synthetic LED and a RAM-only data image.
        entry=entry.replace(b'property:ro.hardware=qcom && property:ro.radio.noril=true',b'property:ro.hardware=ctcvirt')
        shell=shell.replace(b' = qcom ]',b' = ctcvirt ]')
        shell=shell.replace(b'[ "$(getprop ro.radio.noril)" = true ]',b'[ "$(getprop ro.boot.serialno)" = CTCLAB ]')
        require(b'ro.radio.noril' not in entry+shell and b'CTCLAB' in shell,'virtual gate')
        # Forward only the integer records to the output-only guest serial port.
        entry=entry.replace(b'    group shell log readproc',b'    group shell log readproc\n    console console')
        entry+=b'\nservice ctc-watch /system/bin/sh -c "sleep 6; exec tail -n +1 -f /data/local/tmp/ctc-screen-e1.txt"\n    class late_start\n    disabled\n    user shell\n    group shell log readproc\n    console console\n    seclabel u:r:shell:s0\n    oneshot\n'
        entry=entry.replace(b'    start ctc-pixels',b'    start ctc-pixels\n    start ctc-watch')
    else:
        require(b'property:ro.radio.noril=true' in entry and b'ro.radio.noril' in shell and b'ctcvirt' not in shell,'physical test only')
    for path,blob,template,hash_ in [
            (meter,(artifacts/'meter').read_bytes(),light,'f3dfa0a84fe0e65aeaa059aed481513ca7431e73b5b3ab1e9ef3e942f7ade86f'),
            (stats,(artifacts/'frame-arm').read_bytes(),'/system/bin/screencap','b695f088b030d54ba90a9873b01d60e2e210d43102f2c367c51462dfb1ca5a51'),
            (post,shell,'/system/etc/hosts',None),(rc,entry,'/system/etc/init/bootstat.rc',None)]:
        require(not hash_ or sha256(blob).hexdigest()==hash_,'component drift')
        fs.replace(path,blob,template=template)
        require(fs.meta(path)==fs.meta(template) and fs.read(path)==blob,'readback')
    require(fs.meta(meter)[3]==b'u:object_r:hal_light_default_exec:s0\0','read-only LED companion')
    require(fs.meta(stats)[3]==fs.meta(post)[3]==fs.meta(rc)[3]==b'u:object_r:system_file:s0\0','system labels')
