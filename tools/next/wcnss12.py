"""This Qualcomm implementation declares vendor_file_type for wcnss_service."""
from ctc_source import *
board='device/samsung/msm8916-common/'
replace('hardware/qcom-caf/wlan/wcnss-service/Android.mk',
    'ifeq ($(PRODUCT_VENDOR_MOVE_ENABLED),true)\nLOCAL_VENDOR_MODULE := true\nendif\n\nLOCAL_MODULE := wcnss_service',
    'ifneq (,$(filter true,$(PRODUCT_VENDOR_MOVE_ENABLED))$(filter fortunaltectc,$(TARGET_DEVICE)))\nLOCAL_VENDOR_MODULE := true\nendif\n\nLOCAL_MODULE := wcnss_service')
replace(board+'rootdir/etc/init.qcom.rc','service wcnss-service /system/bin/wcnss_service',
        'service wcnss-service /vendor/bin/wcnss_service')
f=board+'sepolicy/vendor/file_contexts'
prop='/(vendor|system/vendor)/bin/wcnss_service'
assert prop in read('device/qcom/sepolicy-legacy-um/legacy/vendor/common/file_contexts')
replace(f,'/system/bin/wcnss_service u:object_r:wcnss_service_exec:s0',
        '# wcnss_service uses the vendor path and the common Qualcomm context.')
export()

