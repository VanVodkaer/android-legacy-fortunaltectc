# Inherit from common
include device/samsung/gprimelte-common/BoardConfigCommon.mk

LOCAL_PATH := device/samsung/fortunaltectc

# Asserts
TARGET_OTA_ASSERT_DEVICE := fortunaltectc

# Kernel
TARGET_KERNEL_VARIANT_CONFIG := msm8916_sec_fortuna_ctc_defconfig

# Partition sizes
BOARD_SYSTEMIMAGE_PARTITION_SIZE    :=  1468006400
BOARD_USERDATAIMAGE_PARTITION_SIZE := 5823774720

# Only for building the first system image and headers. No recovery installer.
TARGET_PREBUILT_KERNEL := device/samsung/fortunaltectc/prebuilt/zImage
TARGET_FORCE_PREBUILT_KERNEL := true
TARGET_SCREEN_DENSITY := 240
# This board has a checked single-revision QCDT. Keep the separate recovery intact.
BOARD_CUSTOM_BOOTIMG_MK := device/samsung/fortunaltectc/boot.mk
BOARD_KERNEL_PREBUILT_DT := device/samsung/fortunaltectc/prebuilt/dt.img
BOARD_MKBOOTIMG_ARGS += --kernel_offset 0x00008000 --ramdisk_offset 0x02000000 --tags_offset 0x01e00000
TARGET_NO_RECOVERY := true

# Qualcomm 19.1 legacy userspace common interfaces for a single-slot Rev.11.
BOARD_SEPOLICY_M4DEFS += ctc_single_slot=true
SYSTEM_EXT_PUBLIC_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/generic/public
SYSTEM_EXT_PUBLIC_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/generic/public/attribute
SYSTEM_EXT_PUBLIC_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/qva/public
SYSTEM_EXT_PUBLIC_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/qva/public/attribute
SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/generic/private
SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/qva/private
SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS += device/lineage/sepolicy/qcom/private
PRODUCT_PUBLIC_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/generic/product/public
PRODUCT_PUBLIC_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/qva/product/public
PRODUCT_PRIVATE_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/generic/product/private
PRODUCT_PRIVATE_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/qva/product/private
BOARD_VENDOR_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/legacy/vendor/common/sysmonapp
BOARD_VENDOR_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/legacy/vendor/ssg
BOARD_VENDOR_SEPOLICY_DIRS += device/qcom/sepolicy-legacy-um/legacy/vendor/common
BOARD_VENDOR_SEPOLICY_DIRS += device/lineage/sepolicy/qcom/dynamic
BOARD_VENDOR_SEPOLICY_DIRS += device/lineage/sepolicy/qcom/vendor
BOARD_VENDOR_SEPOLICY_DIRS += device/lineage/sepolicy/qcom/legacy-vendor

BOARD_VENDOR_SEPOLICY_DIRS += device/samsung/fortunaltectc/sepolicy/vendor

# Select the 3.10.28 profiles only on fortunaltectc.
SOONG_CONFIG_NAMESPACES += ctc_g5309w
SOONG_CONFIG_ctc_g5309w += v1_profiles
SOONG_CONFIG_ctc_g5309w_v1_profiles := true

BOARD_VENDOR_SEPOLICY_DIRS += device/ctc/virt-screen/sepolicy
