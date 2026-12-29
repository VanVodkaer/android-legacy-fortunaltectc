#!/bin/bash
# Repackage the R11 kernel tree and exact R11.2 overlay without phone data.
set -euo pipefail
cd "$TOP"
B="$TOP/build/r11b"
src="$WORK/tools/ctc11b"
dest="$WORK/work/r12/source"
mkdir -p "$dest"
s=$(mktemp -d "$B/src-XXXXXX")
printf '%s\n' "$s" >"$B/last-source-path"
orig="$TOP/build/SM-G5309W-R11-source.tar.gz"
echo "9db7a7723ab47ba94564f4d6916af9b1cf9b829e854f26b5dd27e3242ee40e55  $orig" | sha256sum -c -
tar -xzf "$orig" -C "$s"
cd "$s"
mv README.md README-R11.md
cp "$src/source-cn.md" README.md
mv board/zImage.sha256 board/R11-zImage.sha256
cmp board/config "$TOP/k11bobj/.config"
cmp "$TOP/k11bobj/arch/arm/boot/zImage" "$WORK/work/r12/ctc11/zImage"
sha256sum "$WORK/work/r12/ctc11/zImage" | awk '{print $1 "  zImage"}' > board/zImage.sha256
mkdir -p r11.2/{overlay,installers,port}
cp "$src"/{ctc-regional.rc,ctc-regional.sh,ctc_isp56.h,test_isp.c,system11.py,test_regional.py,package11.py,rebuild_boot.py,boot_switch.py} r11.2/port/
cp "$WORK/tools/"{build-gralloc.sh,ctc-gralloc.c,test-gralloc.c} r11.2/port/
cp "$B"/system.json r11.2/
for mode in full boot-NoRoot boot-Magisk311;do
    folder="$B/ispd-m311"
    if [ "$mode" != full ];then folder="$folder/$mode"; fi
    mkdir -p "r11.2/installers/$mode"
    cp "$folder"/updater/{payload.h,update.c} "$folder"/tested.json "r11.2/installers/$mode/"
done
for file in drivers/media/platform/msm/camera_v2/{camera/camera.c,isp/ctc_isp56.h,isp/msm_isp40.c,isp/msm_isp_util.c} drivers/sensors/k2hh.c include/media/msmb_isp.h;do
    mkdir -p "r11.2/overlay/$(dirname "$file")"
    cp "$TOP/kernel11b/$file" "r11.2/overlay/$file"
done
cp "$WORK/tools/rebuild-ctc-kernel.sh" rebuild-ctc-kernel.sh
python3 - <<'PY'
from pathlib import Path
p=Path('rebuild-ctc-kernel.sh')
s=p.read_text()
assert 'android) obj=k28robj;' in s and '    cd kernel28r' in s
s=s.replace('android) obj=k28robj;','android) obj=k11bobj;')
s=s.replace('    cd kernel28r','''    if [[ ! -e kernel11b ]]; then
        cp -a kernel28r kernel11b
        cp -a r11.2/overlay/. kernel11b/
    fi
    cd kernel11b''')
p.write_text(s)
PY
chmod 755 rebuild-ctc-kernel.sh
echo "89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7  Magisk-v31.1.apk" >>inputs.sha256
# Compare the exact staging tree before packaging.
cp -a kernel28r kernel11b
cp -a r11.2/overlay/. kernel11b/
diff -qr kernel11b "$TOP/kernel11b"
echo 'PASS complete kernel source tree compared'
find r11.2 -type f -print0 |sort -z|xargs -0 sha256sum >R11.2.sha256
out="$B/SM-G5309W-R11.2-source.tar.gz"
tar --sort=name --mtime=@1767225600 --owner=0 --group=0 --numeric-owner -cf - kernel28r board licenses port installer r11.2 rebuild-ctc-kernel.sh README.md README-R11.md inputs.sha256 R11.2.sha256 | gzip -n -4 >"$out"
gzip -t "$out"
cp "$out" "$dest/"
cmp "$out" "$dest/$(basename "$out")"
sha256sum "$out"
echo "Source verified and staged in $dest"
