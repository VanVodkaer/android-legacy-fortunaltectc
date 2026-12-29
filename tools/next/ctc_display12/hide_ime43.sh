#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Preserve original Lineage overlay name, signing key, priority and all existing values.
set -euo pipefail
: "${TOP12:?Set TOP12 to the LineageOS 19.1 source}"
out="${1:?New output directory required}"
test ! -e "$out" && test ! -L "$out"
mkdir -m 700 "$out"
cd "$out"
sdk="$TOP12/prebuilts/sdk/tools/linux/bin"
export PATH="$TOP12/prebuilts/jdk/jdk11/linux-x86/bin:$sdk:$PATH"
sign="$TOP12/build/make/target/product/security"
res="$TOP12/vendor/lineage/overlay/rro_packages/TrebuchetOverlay/res/values/config.xml"
echo "721e65d4b694f140a20ee8101ed421a0403e21e2e32ad9ad394715bc209928ce  $res" |sha256sum -c -
mkdir -p res/values
sed -e '/<\/resources>/d' "$res" >res/values/config.xml
cat >>res/values/config.xml <<'XML'
    <!-- Launcher-only filtering. MainActivity remains available to Android IME settings. -->
    <string-array name="filtered_components" translatable="false">
        <item>org.fcitx.fcitx5.android/org.fcitx.fcitx5.android.ui.main.MainActivity</item>
    </string-array>
</resources>
XML
cat >AndroidManifest.xml <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.android.launcher3.overlay" android:versionCode="32" android:versionName="12">
    <application android:hasCode="false" android:extractNativeLibs="true"/>
    <uses-sdk android:minSdkVersion="32" android:targetSdkVersion="32"/>
    <overlay android:targetPackage="com.android.launcher3" android:isStatic="true" android:priority="100"/>
</manifest>
XML
aapt2 compile --dir res -o items.zip
aapt2 link --manifest AndroidManifest.xml -I "$TOP12/prebuilts/sdk/32/public/android.jar" --no-resource-deduping --no-resource-removal -o raw.apk items.zip
zipalign 4 raw.apk aligned.apk
p=TrebuchetOverlay.apk
java -jar "$sdk/../lib/apksigner.jar" sign --key "$sign/testkey.pk8" --cert "$sign/testkey.x509.pem" --v4-signing-enabled false --min-sdk-version 32 --out "$p" aligned.apk
zipalign -c 4 "$p"
java -jar "$sdk/../lib/apksigner.jar" verify --print-certs "$p" |grep -F 'Signer #1 certificate SHA-256 digest: a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc'
aapt2 dump resources "$p" >resources.txt
grep -F 'org.fcitx.fcitx5.android/org.fcitx.fcitx5.android.ui.main.MainActivity' resources.txt
grep -F 'array/filtered_components' resources.txt
grep -F 'wallpaper_picker_package' resources.txt
grep -F 'config_header_protection_supported' resources.txt
test "$(grep -c 'resource 0x' resources.txt)" = 3
sha256sum "$p"
