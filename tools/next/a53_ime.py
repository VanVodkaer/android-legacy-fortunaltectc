"""F-Droid ARM64 小企鹅。保留发布者签名及原始 APK，单独排放 24 个 ARM64 原生库。"""
import hashlib,zipfile,io,re
from pathlib import Path
digest='8e5de1036aea1f55895b39b4fc25a2d563e7b0663fa2708c86598f81768b106d'
def sha(x):return hashlib.sha256(x).hexdigest()
def libs(apk):
    assert sha(apk)==digest
    with zipfile.ZipFile(io.BytesIO(apk)) as z:
        payload={}
        for s in z.infolist():
            if not s.filename.startswith('lib/'):continue
            assert re.fullmatch('lib/arm64-v8a/lib[a-zA-Z0-9_+.-]+[.]so',s.filename),s.filename
            data=z.read(s)
            assert data[:6]==b'\x7fELF\x02\x01' and data[18:20]==b'\xb7\0'
            name=Path(s.filename).name
            assert name not in payload
            payload[name]=data
        assert len(payload)==24
        return payload
def include(lab,root,device,put):
    apk=(lab/'download/fcitx-arm64-v112.apk').read_bytes()
    folder=device/'app/Fcitx5'
    put(folder/'Fcitx5.apk',apk)
    binaries=libs(apk)
    for name,content in binaries.items():put(folder/'native'/name,content)
    put(folder/'Android.mk','''LOCAL_PATH := $(call my-dir)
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
LOCAL_PREBUILT_JNI_LIBS := '''+' '.join('native/'+name for name in sorted(binaries))+'''
include $(BUILD_PREBUILT)
''')
    for file,package in [
        ('vendor/lineage/config/common_mobile.mk','ThemePicker'),
        ('build/make/target/product/full_base.mk','LiveWallpapersPicker'),
        ('build/make/target/product/mainline_system.mk','LiveWallpapersPicker'),
        ('build/make/target/product/generic_system.mk','LiveWallpapersPicker'),
        ('build/make/target/product/handheld_system.mk','NfcNci')]:
        p=Path(file)
        text=(root/p).read_text()
        pattern='(?m)^(    )'+re.escape(package)+r'(?= *(?:\\)?$)'
        out,total=re.subn(pattern,lambda m:m[1]+'$(if $(filter lineage_ctcvirt64,$(TARGET_PRODUCT)),,'+package+')',text)
        assert total==1,(file,total)
        put(p,out)
def verify(im):
    folder='/system/product/app/Fcitx5/'
    apk=im.read(folder+'Fcitx5.apk')
    hashes={}
    for n,src in libs(apk).items():
        data=im.read(folder+'lib/arm64/'+n)
        assert data==src,n
        hashes[n]=sha(data)
    for n in ('/system/app/LiveWallpapersPicker','/system/app/NfcNci','/system/system_ext/priv-app/ThemePicker'):
        assert not im.exists(n),n
    for n in ('/system/product/app/LatinIME/LatinIME.apk','/system/fonts/NotoSansCJK-Regular.ttc','/system/fonts/NotoSerifCJK-Regular.ttc'):
        assert im.exists(n),n
    return dict(sha256=digest,libraries=hashes,apk_bytes=len(apk),versionCode=112,primaryCpuAbi='arm64-v8a',preinstalled=True)
