# SM-G5309W, offline experimental boot image only.
$(INSTALLED_DTIMAGE_TARGET): $(BOARD_KERNEL_PREBUILT_DT) | $(ACP)
	$(transform-prebuilt-to-target)

.PHONY: dtimage
dtimage: $(INSTALLED_DTIMAGE_TARGET)

$(INSTALLED_BOOTIMAGE_TARGET): $(MKBOOTIMG) $(INSTALLED_KERNEL_TARGET) $(INTERNAL_BOOTIMAGE_FILES) $(BOOTIMAGE_EXTRA_DEPS)
	$(call pretty,"Rev11 Android 12L lab image: $@")
	$(hide) $(MKBOOTIMG) --kernel $(INSTALLED_KERNEL_TARGET) $(INTERNAL_BOOTIMAGE_ARGS) $(INTERNAL_MKBOOTIMG_VERSION_ARGS) $(BOARD_MKBOOTIMG_ARGS) --output $@
	$(hide) echo -n "SEANDROIDENFORCE" >> $@
	$(hide) $(call assert-max-image-size,$@,$(BOARD_BOOTIMAGE_PARTITION_SIZE),raw)
