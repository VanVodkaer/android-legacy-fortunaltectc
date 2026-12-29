#!/usr/bin/env python3
"""Integrate 19.1 Qualcomm domain policy for present hardware. No test rules or A/B control."""
import policy_preview as pp
from ctc_source import *
import subprocess as sp
from pathlib import Path
import os,json,sys,hashlib
here=Path(__file__).resolve().parent
out=pp.dest
labels=r'''
# SM-G5309W Rev.11 service entry points, single-slot non-Treble paths.
/(vendor|system/vendor)/bin/hw/android\.hardware\.light@2\.0-service\.msm8916 u:object_r:hal_light_default_exec:s0
/(vendor|system/vendor)/bin/hw/android\.hardware\.power\.stats@1\.0-service\.mock u:object_r:hal_power_stats_default_exec:s0
/(vendor|system/vendor)/bin/hw/vendor\.lineage\.touch@1\.0-service\.samsungfake u:object_r:hal_lineage_touch_default_exec:s0
/(vendor|system/vendor)/bin/init\.link_ril_db\.sh u:object_r:qti_init_shell_exec:s0
/(vendor|system/vendor)/bin/init\.qcom\.fm\.sh u:object_r:qti_init_shell_exec:s0
/(vendor|system/vendor)/bin/init\.qcom\.uicc\.sh u:object_r:qti_init_shell_exec:s0
/system/bin/wcnss_service u:object_r:wcnss_service_exec:s0
/sys/devices/soc\.0/1a00000\.qcom,mdss_mdp/qcom,mdss_fb_primary\.[0-9]+/leds/lcd-backlight(/.*)? u:object_r:sysfs_leds:s0
'''
def stage():
    os.chdir(root)
    d=pp.device
    files={str(p.relative_to(out/'changes')):p.read_text() for p in (out/'changes').rglob('*.te')}
    assert set(files)=={d+'file.te','system/sepolicy/private/su.te','device/lineage/sepolicy/common/private/backuptool.te',
         pp.q+'generic/private/qti-testscripts.te',pp.q+'legacy/vendor/common/hal_bootctl.te'},list(files)
    def add(n,txt):
        old=read(n) if path(n).is_file() else ''
        files[n]=old if txt in old else old.rstrip('\n')+'\n'+txt
    add(d+'file_contexts',labels)
    add(d+'property_contexts','persist.vendor.debug.sensors. u:object_r:vendor_sensors_dbg_prop:s0 prefix string\n')
    add(d+'genfs_contexts','genfscon sysfs /devices/soc.0/1a00000.qcom,mdss_mdp/qcom,mdss_fb_primary.134/leds/lcd-backlight u:object_r:sysfs_leds:s0\n')
    r='device/samsung/msm8916-common/rootdir/etc/init.qcom.rc'
    rc=read(r)
    cmd='''on init
    # Reapply the exact Rev.11 backlight label before starting the light HAL.
    restorecon_recursive /sys/devices/soc.0/1a00000.qcom,mdss_mdp/qcom,mdss_fb_primary.134/leds/lcd-backlight
    chown system system /sys/class/leds/lcd-backlight/brightness
    chmod 0660 /sys/class/leds/lcd-backlight/brightness
'''
    assert rc.count('\non init\n')==1
    files[r]=rc if cmd in rc else rc.replace('\non init\n','\n'+cmd,1)
    bc='device/samsung/fortunaltectc/BoardConfig.mk'
    # Use only the production 19.1 common layer. No target-specific files for
    # an unrelated Qualcomm platform. No optional diagnostics or boot slots.
    groups=[
        ('SYSTEM_EXT_PUBLIC_SEPOLICY_DIRS',pp.pub[:4]),
        ('SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS',pp.priv[:2]+[pp.los+'private']),
        ('PRODUCT_PUBLIC_SEPOLICY_DIRS',pp.pub[4:]),
        ('PRODUCT_PRIVATE_SEPOLICY_DIRS',pp.priv[2:4]),
        ('BOARD_VENDOR_SEPOLICY_DIRS',pp.vendor)]
    mk='\n# Qualcomm 19.1 legacy userspace common interfaces for a single-slot Rev.11.\nBOARD_SEPOLICY_M4DEFS += ctc_single_slot=true\n'
    for var,dirs in groups:
        for folder in dirs:
            assert Path(folder).is_dir(),folder
            mk+=var+' += '+folder+'\n'
    add(bc,mk)
    for name,s in files.items():
        p=out/'overlay'/name
        p.parent.mkdir(exist_ok=True,parents=True)
        p.write_text(s)
    return files
def preflight(files):
    host=Path('out/host/linux-x86/bin')
    cmd=(out/'selected').read_text().splitlines()[3].split(' -c "')[1].split(' >')[0].split()
    assert cmd[0].endswith('/m4')
    sources=[p for p in cmd if p.endswith('/file_contexts')]
    inputs=[str(out/'overlay'/p) if p in files else p for p in sources]
    for base in pp.vendor:
        f=Path(base,'file_contexts')
        if f.is_file():inputs.append(str(f))
    env=os.environ.copy()
    env.pop('LD_LIBRARY_PATH',None)
    with (out/'vendor.fc').open('wb') as dest:
        sp.run([cmd[0],'--fatal-warnings','-s','-D','ctc_single_slot=true',*inputs],env=env,stdout=dest,check=True)
    sp.run([host/'checkfc',out/'userdebug-1.bin',out/'vendor.fc'],check=True,env=env)
    sp.run([host/'fc_sort','-i',out/'vendor.fc','-o',out/'sorted.fc'],check=True,env=env)
    sp.run([host/'sefcontext_compile','-o',out/'sorted.bin',out/'sorted.fc'],check=True,env=env)
    print('Vendor contexts accepted by checkfc, fc_sort and sefcontext_compile')
    return {n:hashlib.sha256(s.encode()).hexdigest() for n,s in files.items()}
def main():
    files=stage()
    hashes=preflight(files)
    if '--apply' in sys.argv:
        assert not (lab/'los19/out/.lock').is_dir()
        for n,s in files.items():save(n,s)
        export()
        # The prebuilt blob is already part of the complete per-device snapshot.
        z=path('device/samsung/fortunaltectc/prebuilt/zImage')
        assert z.is_file() and not z.is_symlink()
        kernel=(lab/'sid32/board-fixed/zImage').read_bytes()
        h=hashlib.sha256(kernel).hexdigest()
        assert h=='02b2d307752a8185085672f464cdcb2597a4e50723567bbbc264111c2791677f'
        assert hashlib.sha256(z.read_bytes()).hexdigest() in (h,'34567f040fac9e57a529cd813628d331cf6c76d17d15d2eaab7f284bbb86520d')
        if z.read_bytes()!=kernel:z.write_bytes(kernel)
        hashes['device/samsung/fortunaltectc/prebuilt/zImage']=h
        print('Updated board files and SID kernel in unpublished development tree.')
    (out/'preflight-files.json').write_text(json.dumps(hashes,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()

