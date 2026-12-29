"""Stage only the selected legacy property names. Reuse checked, narrow HAL policy types."""
from ctc_source import *
import subprocess as sp
device='device/samsung/fortunaltectc/'
qdir=device+'sepolicy/vendor'
pc=qdir+'/property_contexts'
vc=device+'vendor.prop'
bc=device+'BoardConfig.mk'
# The camera vendor module chooses an anti-flicker frequency. Let it keep
# ownership of that single key. No generic property write grants are added.
contexts='''# Samsung camera and Qualcomm RIL use the old, unprefixed names on this board.
persist.soc_camera.flicker u:object_r:camera_prop:s0 exact enum 50hz 60hz
persist.data.qmi.adb_logmask u:object_r:vendor_radio_prop:s0 exact string
'''
props='''# This board shipped with KitKat (product_launched_with_k.mk).
# The platform filters this key from /system/build.prop.
ro.product.first_api_level=19
# 3.10.28 uses the kernel LMK. Do not request absent per-process memory groups.
ro.config.per_app_memcg=false
'''
def stage():
    area=lab/'compat32/board'
    area.mkdir(parents=True,exist_ok=True)
    out=root/'out'
    host=out/'host/linux-x86/bin'
    product=out/'target/product/fortunaltectc/system'
    vd=product/'vendor/etc/selinux'
    se=vd/'precompiled_sepolicy'
    b=(product/'vendor/lib/hw/camera.vendor.msm8916.so').read_bytes()
    for x in [b'persist.soc_camera.flicker',b'50hz',b'60hz']:assert x+b'\0' in b
    assert 'product_launched_with_k.mk' in read('device/samsung/gprimelte-common/lineage.mk')
    assert 'PRODUCT_SHIPPING_API_LEVEL := 19' in read('build/make/target/product/product_launched_with_k.mk')
    assert '$(wildcard $(TARGET_DEVICE_DIR)/vendor.prop)' in read('build/make/core/sysprop.mk')
    for cfg in [lab/'arm32/config.virt',lab/'sid32/board-fixed/config']:
        assert 'CONFIG_MEMCG=y' not in cfg.read_text() and 'CONFIG_ANDROID_LOW_MEMORY_KILLER=y' in cfg.read_text()
    assert read(bc).count('BOARD_VENDOR_SEPOLICY_DIRS += '+qdir)<=1
    statement='\nBOARD_VENDOR_SEPOLICY_DIRS += '+qdir+'\n'
    files={pc:contexts,vc:props,bc:read(bc) if statement in read(bc) else read(bc).rstrip()+'\n'+statement}
    for n in [pc,vc]:assert not path(n).exists() or read(n)==files[n],n
    (area/'add-props').write_text(props)
    (area/'add-contexts').write_text(contexts)
    vendor=(vd/'vendor_property_contexts').read_text()
    if 'persist.soc_camera.flicker ' not in vendor:vendor=vendor.rstrip()+'\n'+contexts
    add=area/'vendor_property_contexts'
    add.write_text(vendor)
    merged=[product/'etc/selinux/plat_property_contexts',
        product/'system_ext/etc/selinux/system_ext_property_contexts',add]
    sp.run([host/'checkfc','-p',se,add],check=True)
    sp.run([host/'property_info_checker',se,*merged],check=True)
    print('Valid typed properties with current compiled policy')
    return files
if __name__=='__main__':
    files=stage()
    if '--apply' in sys.argv:
        for f,content in files.items():save(f,content)
        export()

