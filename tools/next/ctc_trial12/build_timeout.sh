#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Compile the screen timeout overlay with the pinned LineageOS platform key.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)/timeout"
out="${1:?New output directory required}"
export PATH="$JAVA_HOME/bin:$SDK:$PATH"
test ! -L "$out"
mkdir "$out"
cd "$out"

aapt2 compile --dir "$src/res" -o items.zip
aapt2 link --manifest "$src/AndroidManifest.xml" \
    -I "$TOP12/prebuilts/sdk/32/public/android.jar" \
    --no-resource-deduping --no-resource-removal -o raw.apk items.zip
zipalign -f 4 raw.apk aligned.apk
signer="$SDK/../lib/apksigner.jar"
java -jar "$signer" sign --key "$SIGN/platform.pk8" --cert "$SIGN/platform.x509.pem" \
    --min-sdk-version 32 --v4-signing-enabled false --out CtcTimeout.apk aligned.apk
zipalign -c 4 CtcTimeout.apk
java -jar "$signer" verify --print-certs CtcTimeout.apk | grep 'SHA-256'
aapt2 dump resources CtcTimeout.apk | sed -n '1,10p'
aapt2 dump xmltree --file res/xml/overlays.xml CtcTimeout.apk | sed -n '1,9p'
aapt2 dump xmltree --file AndroidManifest.xml CtcTimeout.apk | \
    grep -E 'priority|Static|targetPackage|hasCode|resourcesMap'
sha256sum CtcTimeout.apk
