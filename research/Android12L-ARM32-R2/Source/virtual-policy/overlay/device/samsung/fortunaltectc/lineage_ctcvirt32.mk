PRODUCT_LOCALES := zh_CN en_US zh_TW
# Inherit from common
$(call inherit-product, device/samsung/gprimelte-common/lineage.mk)
$(call inherit-product, device/samsung/fortunaltectc/device.mk)

## Device identifier. This must come after all inclusions
PRODUCT_DEVICE := fortunaltectc
PRODUCT_NAME := lineage_ctcvirt32
PRODUCT_BRAND := samsung
PRODUCT_MODEL := SM-G5309W
PRODUCT_MANUFACTURER := samsung
PRODUCT_CHARACTERISTICS := phone
PRODUCT_SYSTEM_PROPERTIES += \
    ro.ctc.revision=12L-dev \
    ro.ctc.board=G5309W-A12L-AOI1 \
    persist.sys.timezone=Asia/Shanghai \
    ro.ctc.product=SM-G5309W
PRODUCT_PROPERTY_OVERRIDES += \
    ro.sf.lcd_density=240 \
    ro.multisim.simslotcount=2 \
    persist.radio.multisim.config=dsds \
    rild.libpath2=/vendor/lib/libsec-ril-dsds.so \
    ro.multisim.audio_follow_default_sim=false \
    ro.telephony.ril.config=simactivation

# Disposable virtual target.
PRODUCT_REQUIRES_INSECURE_EXECMEM_FOR_SWIFTSHADER := true
