#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Unprivileged control-flow tests. No real mount, init, ADB, SELinux or phone."""
from pathlib import Path
import subprocess
import tempfile
import os

SOURCE = Path(__file__).with_name("session.sh").read_text(encoding="utf8")
MOCK = r'''
ram_on=0
w_on=0
a_on=0
process=101
elapsed=0
id() { echo 0; }
getprop() {
    case "$1" in
        ro.product.model) echo SM-G5309W;;
        ro.product.device) echo fortunaltectc;;
        ro.build.version.sdk) echo 32;;
        ro.bootloader) echo G5309WKEU1AOI1;;
        sys.boot_completed) echo 1;;
        init.svc.*) echo running;;
        *) exit 9;;
    esac
}
readlink() { echo "$2"; }
getenforce() { echo Enforcing; }
pidof() { echo "$process"; }
mount() {
    case "$*" in
        *' tmpfs '*) test "$scenario" != no_ram || return 1; ram_on=1;;
        *camera.device*) test "$scenario" != no_a || return 1; a_on=1;;
        *camera.msm*) test "$scenario" != no_w || return 1; w_on=1;;
        *) exit 30;;
    esac
    echo "mount:$ram_on$a_on$w_on"
}
umount() {
    case "$*" in
        *camera.device*) a_on=0;;
        *camera.msm*) w_on=0;;
        *ram) ram_on=0;;
        *) exit 31;;
    esac
    echo "unmount:$ram_on$a_on$w_on"
}
mkdir() { :; }
rmdir() { echo "rest:$ram_on$a_on$w_on"; }
stat() { echo 202; }
ls() { echo u:object_r:vendor_file:s0; }
chown() { :; }
chmod() { :; }
chcon() { test "$scenario" != no_label; }
cat() { :; }
setprop() {
    test "$1" = ctl.restart && test "$2" = vendor.camera-provider-2-4 || exit 43
    echo "restart:$ram_on$a_on$w_on"
    if test "$scenario" = restart && test "$a_on" = 1; then return 1; fi
    process=$((process+1))
}
sleep() {
    elapsed=$((elapsed+1))
    if test "$scenario" != expiry && test "$elapsed" -ge 2; then : > "$stage/end"; fi
}
grep() { :; }
awk() { echo u:object_r:vendor_file:s0; }
mock_mounted() {
    case "$1" in
        *camera.device*) test "$a_on" = 1;;
        *camera.msm*) test "$w_on" = 1;;
        *ram) test "$ram_on" = 1;;
        *) return 1;;
    esac
}
mock_check() {
    case "$1" in
        *'/proc/'*) test "$scenario" != namespace;;
        "$wrapper") if test "$w_on" = 1; then test "$2" = "$w1"; else test "$2" = "$w0"; fi;;
        "$adapter") if test "$a_on" = 1; then test "$2" = "$a1"; else test "$2" = "$a0"; fi;;
        *w.so) test "$scenario" != wrong_source;;
        *) return 0;;
    esac
}
'''

def run(case):
    if os.getuid() == 0:
        raise RuntimeError("run tests unprivileged")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        stage = folder / "ctc-hd1-baad1234"
        stage.mkdir()
        (stage / "ram").mkdir()
        fake = SOURCE.replace("/data/local/tmp/", temp + "/")
        fake = fake.replace('test ! -e "$ram"', 'test -d "$ram"')
        fake = fake.replace('test -r "/proc/$pid/maps"', "true")
        fake = fake.replace('test -r "/proc/$cur/maps"', "true")
        fake = fake.replace('check() {', 'unused_check() {').replace('mounted() {', 'unused_mounted() {')
        fake = fake.replace("mounted ", "mock_mounted ").replace("check ", "mock_check ")
        script = MOCK + "\n" + fake
        result = subprocess.run(["/bin/sh", "-s", "--", str(stage), "live-pair"], text=True,
                                input=script, capture_output=True, timeout=5,
                                env={"PATH": "/nonexistent", "scenario": case}, cwd=temp)
        log = stage / "session.log"
        output = log.read_text() if log.is_file() else result.stderr
        if case == "wrong_source":
            assert result.returncode and "refused payload" in output and not log.exists(), output
            return
        assert "rest:000" in output and "HD1_BASE_FILES_RESTORED" in output, output
        assert ("HD1_PAIR_READY" in output) == (case in ("done", "expiry")), output
        assert (result.returncode == 0) == (case in ("done", "expiry")), output
        if 'mount:110' in output:
            assert 'unmount:100' in output and 'restart:100' in output, output
        if 'mount:111' in output:
            assert output.index("unmount:110") < output.index("unmount:100"), output
        assert "not found" not in output, output


if __name__ == "__main__":
    scenarios = ("wrong_source", "no_ram", "no_label", "no_a", "no_w", "restart", "namespace", "done", "expiry")
    for scenario in scenarios:
        run(scenario)
        print("PASS", scenario)
