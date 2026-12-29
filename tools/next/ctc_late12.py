"""Board-only service selection after examining the complete installed R11 and R12 image trees."""
from ctc_source import *
import re
product='device/samsung/fortunaltectc/'
shared='device/samsung/msm8916-common/'
def apply():
    f='device/qcom/sepolicy-legacy-um/legacy/vendor/common/bootanim.te'
    old='userdebug_or_eng('+chr(96)+"allow bootanim self:process execmem;')"
    guarded="ifelse(ctc_single_slot, "+chr(96)+"true', "+chr(96)+"', "+chr(96)+old+"')"
    replace(f,old,guarded)
    # The shipping, framework-selected RIL does not use netmgrd. The WiFi
    # factory tool is missing its factory dependency. libfmjni uses /dev/radio0,
    # and this target does not declare the optional QTI FM HIDL implementation.
    assert 'ro.use_data_netmgrd=false' in read(shared+'system_prop.mk')
    f='vendor/samsung/msm8916-common/msm8916-common-vendor.mk'
    mk=read(f)
    targets='$(filter lineage_fortunaltectc lineage_ctcvirt32,$(TARGET_PRODUCT))'
    for name in ['bin/netmgrd','bin/wlandutservice','lib/hw/vendor.qti.hardware.fm@1.0-impl.so']:
        entry='vendor/samsung/msm8916-common/proprietary/vendor/'+name+':$(TARGET_COPY_OUT_VENDOR)/'+name
        scoped='$(if '+targets+',,'+entry+')'
        if scoped in mk:continue
        assert mk.count(entry)==1,name
        mk=mk.replace(entry,scoped)
    save(f,mk)
    rc=read(shared+'rootdir/etc/init.qcom.rc')
    # These six programs are absent on this hardware target in BOTH Android 11
    # and 12. No substitute TrustZone, performance or factory binaries.
    skipped=['vendor.qseecomd','perfd','start_hci_filter','sensors','ipacm','usb_uicc_daemon',
             'vendor.netmgrd','vendor.wlandutservice']
    for name in skipped:
        rc,n=re.subn('^service '+re.escape(name)+r' [^\n]*\n(?:[ \t]+[^\n]*\n)*\n?', '',rc,flags=re.M)
        assert n==1,name
    for prop in ['wc_transport.start_hci=true','wc_transport.start_hci=false','ro.use_data_netmgrd=false']:
        rc,n=re.subn('^on property:'+re.escape(prop)+r'\n(?:[ \t]+[^\n]*\n)*\n?', '',rc,flags=re.M)
        assert n==1,prop
    for n in skipped:assert not re.search('^\\s*(start|stop|restart) '+re.escape(n)+'$',rc,re.M)
    assert 'service wcnss-service /vendor/bin/wcnss_service' in rc
    assert 'service vendor.qmuxd /vendor/bin/qmuxd' in rc
    save(shared+'rootdir/etc/init.fortunaltectc.rc',rc)
    prefix='LOCAL_MODULE       := init.qcom.rc\nLOCAL_MODULE_TAGS  := optional\nLOCAL_MODULE_CLASS := ETC\n'
    replace(shared+'rootdir/Android.mk',prefix+'LOCAL_SRC_FILES    := etc/$(LOCAL_MODULE)',
            prefix+'LOCAL_SRC_FILES    := etc/$(if $(filter fortunaltectc,$(TARGET_DEVICE)),init.fortunaltectc.rc,$(LOCAL_MODULE))')
    export()
if __name__=='__main__':apply()

