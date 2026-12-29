#!/bin/bash
# Offline build for the existing WSL tree. Never communicates with the phone.
set -euo pipefail
export WORK=${WORK:-$(cd "$(dirname "$0")/.." && pwd)}
export TOP=${TOP:-$HOME/g5309w}
cd "$TOP"
export PATH="$TOP/cross/usr/bin:$TOP/sysroot/usr/bin:$PATH"
export LD_LIBRARY_PATH="$TOP/cross/usr/lib/x86_64-linux-gnu:$TOP/cross/usr/lib/x86_64-linux-gnu/android:$TOP/sysroot/usr/lib/x86_64-linux-gnu:$TOP/sysroot/usr/lib/x86_64-linux-gnu/android:${LD_LIBRARY_PATH:-}"
export PYTHONPATH="$TOP/cross/usr/lib/python3/dist-packages:$TOP/sysroot/usr/lib/python3/dist-packages:$WORK/tools"
export CTC_HW=1
unset CTC_TRIAL
mkdir -p "$WORK/logs" "$WORK/work/ctc11"
if [[ "${1:-}" != --reuse-kernel ]]; then
    bash "$WORK/tools/build-compat-android.sh" >"$WORK/logs/k28rel.log" 2>&1
fi
test -s k28robj/System.map
if grep -q 'ctc_trial_' k28robj/System.map || grep -q 'ctc_trial_' kernel28r/kernel/sys.c; then
    echo 'This kernel was built for the limited trial. Rebuild without CTC_TRIAL.' >&2
    exit 2
fi
for sym in pn547_probe hdd_wlan_startup; do grep -q " $sym$" k28robj/System.map; done
cp k28robj/arch/arm/boot/zImage "$WORK/work/ctc11/zImage"
cp k28robj/.config "$WORK/work/ctc11/config"
python3 "$WORK/tools/test_reboot.py" | tee "$WORK/logs/reboot-routing.log"
python3 "$WORK/tools/test_camera_state.py" | tee "$WORK/logs/camera-guard.log"
python3 "$WORK/tools/test_display_state.py" | tee "$WORK/logs/display-layout.log"
bash "$WORK/tools/build-recovery-kernel.sh" > "$WORK/logs/recovery-kernel-build.log" 2>&1
bash "$WORK/tools/build-recovery-start.sh"
python3 "$WORK/tools/bootimage.py"
python3 -u "$WORK/tools/port_system.py" >"$WORK/logs/port-system.log" 2>&1
tail -3 "$WORK/logs/port-system.log"
bash "$WORK/tools/build-updater.sh" >"$WORK/logs/build-updater.log" 2>&1
python3 -u "$WORK/tools/pack_rom.py" | tee "$WORK/logs/pack.log"
python3 -u "$WORK/tools/verify_artifacts.py" >"$WORK/logs/final-verification.log" 2>&1
tail -3 "$WORK/logs/final-verification.log"
python3 -u "$WORK/tools/test_installer.py" --full arm >"$WORK/logs/test-installer-arm.log" 2>&1
tail -2 "$WORK/logs/test-installer-arm.log"
