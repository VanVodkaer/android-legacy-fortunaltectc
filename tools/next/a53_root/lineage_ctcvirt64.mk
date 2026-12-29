# A real arm64 + arm 12L build. This product is for QEMU virt only.
# It does not advertise phone peripherals, a Samsung identity or a flash target.
CTC64_PATH := device/ctc/ctcvirt64
TARGET_SCREEN_WIDTH := 540
TARGET_SCREEN_HEIGHT := 960
PRODUCT_RELEASE_NAME := CTC ARMv8 development guest
PRODUCT_TYPE := go
PRODUCT_LOCALES := zh_CN en_US zh_TW
PRODUCT_AAPT_CONFIG := normal hdpi xhdpi
PRODUCT_AAPT_PREF_CONFIG := hdpi
PRODUCT_CHARACTERISTICS := nosdcard
# FVP configuration for the networkless QEMU target only.
PRODUCT_REQUIRES_INSECURE_EXECMEM_FOR_SWIFTSHADER := true
# Give the lab's MCC 460 time source priority over the common overlay.
PRODUCT_PACKAGE_OVERLAYS += $(CTC64_PATH)/overlay
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit.mk)
$(call inherit-product, vendor/lineage/config/common_mini_tablet_wifionly.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/go_defaults.mk)

PRODUCT_NAME := lineage_ctcvirt64
PRODUCT_DEVICE := ctcvirt64
PRODUCT_MODEL := Cortex-A53 Rev11 virtual lab
PRODUCT_BRAND := CTC-Lab
PRODUCT_MANUFACTURER := CTC-Lab
PRODUCT_SYSTEM_PROPERTIES += \
    ro.ctc.revision=12L-arm64-lab \
    ro.ctc.board=VIRTUAL-A53 \
    persist.sys.timezone=Asia/Shanghai \
    ro.sf.lcd_density=240 \
    ro.opengles.version=196608 \
    ro.hardware.gralloc=default \
    ro.hardware.egl=swiftshader \
    ro.config.per_app_memcg=false \
    ro.radio.noril=true \
    ro.hw_timeout_multiplier=16 \
    debug.sf.nobootanimation=1 \
    debug.renderengine.backend=gles \
    qemu.hw.mainkeys=0
PRODUCT_DEFAULT_PROPERTY_OVERRIDES += ro.adb.secure=1
PRODUCT_VENDOR_PROPERTIES += ro.vndk.version=$(PLATFORM_VNDK_VERSION)
PRODUCT_PACKAGES += Fcitx5
PRODUCT_PACKAGES += \
    android.hardware.audio.service \
    android.hardware.audio@6.0-impl:32 \
    android.hardware.audio.effect@6.0-impl:32 \
    audio.primary.default \
    audio.r_submix.default \
    android.hardware.drm@1.0-service \
    android.hardware.drm@1.0-impl \
    android.hardware.drm@1.4-service.clearkey \
    android.hardware.gatekeeper@1.0-service.software \
    android.hardware.graphics.allocator@2.0-service \
    android.hardware.graphics.allocator@2.0-impl \
    android.hardware.graphics.composer@2.1-service \
    android.hardware.graphics.mapper@2.0-impl \
    android.hardware.health@2.1-impl \
    android.hardware.health@2.1-service \
    android.hardware.keymaster@4.0-service \
    android.hardware.keymaster@4.0-impl \
    android.hardware.power-service.example \
    android.hardware.lights-service.example \
    android.hardware.memtrack-service.example \
    android.hardware.sensors@2.1-service.mock \
    android.hardware.thermal@2.0-service.mock \
    android.hardware.vibrator-service.example \
    android.hardware.media.omx@1.0-service \
    gralloc.default:32 gralloc.default:64 \
    libEGL_swiftshader:32 libEGL_swiftshader:64 \
    libGLESv1_CM_swiftshader:32 libGLESv1_CM_swiftshader:64 \
    libGLESv2_swiftshader:32 libGLESv2_swiftshader:64
PRODUCT_COPY_FILES += \
    $(CTC64_PATH)/fstab.ctcvirt:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.ctcvirt \
    $(CTC64_PATH)/fstab.ctcvirt:$(TARGET_COPY_OUT_RAMDISK)/fstab.ctcvirt \
    $(CTC64_PATH)/init.ctcvirt.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/hw/init.ctcvirt.rc \
    $(CTC64_PATH)/ctc-monitor.rc:$(TARGET_COPY_OUT_SYSTEM)/etc/init/ctc-monitor.rc \
    $(CTC64_PATH)/ctc-postboot.sh:$(TARGET_COPY_OUT_SYSTEM)/etc/ctc-postboot.sh \
    $(CTC64_PATH)/ctc-ime.sh:$(TARGET_COPY_OUT_SYSTEM)/etc/ctc-ime.sh \
    $(CTC64_PATH)/ctc-weichi.sh:$(TARGET_COPY_OUT_SYSTEM)/etc/ctc-weichi.sh \
    frameworks/av/services/audiopolicy/config/audio_policy_configuration_generic.xml:$(TARGET_COPY_OUT_VENDOR)/etc/audio_policy_configuration.xml \
    frameworks/av/services/audiopolicy/config/primary_audio_policy_configuration.xml:$(TARGET_COPY_OUT_VENDOR)/etc/primary_audio_policy_configuration.xml \
    frameworks/av/services/audiopolicy/config/r_submix_audio_policy_configuration.xml:$(TARGET_COPY_OUT_VENDOR)/etc/r_submix_audio_policy_configuration.xml \
    frameworks/av/services/audiopolicy/config/audio_policy_volumes.xml:$(TARGET_COPY_OUT_VENDOR)/etc/audio_policy_volumes.xml \
    frameworks/av/services/audiopolicy/config/default_volume_tables.xml:$(TARGET_COPY_OUT_VENDOR)/etc/default_volume_tables.xml

