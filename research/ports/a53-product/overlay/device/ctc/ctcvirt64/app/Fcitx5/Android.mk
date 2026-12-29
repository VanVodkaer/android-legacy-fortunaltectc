LOCAL_PATH := $(call my-dir)
include $(CLEAR_VARS)
LOCAL_MODULE := Fcitx5
LOCAL_PRODUCT_MODULE := true
LOCAL_MODULE_CLASS := APPS
LOCAL_MODULE_SUFFIX := $(COMMON_ANDROID_PACKAGE_SUFFIX)
LOCAL_SRC_FILES := Fcitx5.apk
LOCAL_CERTIFICATE := PRESIGNED
LOCAL_REPLACE_PREBUILT_APK_INSTALLED := $(LOCAL_PATH)/Fcitx5.apk
LOCAL_DEX_PREOPT := false
LOCAL_MULTILIB := 64
LOCAL_PREBUILT_JNI_LIBS := native/libFcitx5Config.so native/libFcitx5Core.so native/libFcitx5Utils.so native/libIMECore.so native/libIMEPinyin.so native/libIMETable.so native/libandroidfrontend.so native/libandroidkeyboard.so native/libandroidnotification.so native/libc++_shared.so native/libchttrans.so native/libclipboard.so native/libfullwidth.so native/libimselector.so native/libluaaddonloader.so native/libnative-lib.so native/libpinyin.so native/libpinyinhelper.so native/libpunctuation.so native/libquickphrase.so native/libscel2org5.so native/libspell.so native/libtable.so native/libunicode.so
include $(BUILD_PREBUILT)
