#!/usr/bin/env bash
# Reproducible SDK-only alternative for machines without Gradle repository access.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ANDROID_HOME:?Set ANDROID_HOME to your Android SDK}"
: "${JAVA_HOME:?Set JAVA_HOME to a JDK 17 or 21 directory}"
ndk="$ANDROID_HOME/ndk/27.0.12077973"
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
src=app/src/main
out="$PWD/build/standalone"
mkdir -p "$out"
python3 prepare.py
rm -rf "$out/classes" "$out/package"
mkdir -p "$out/classes" "$out/package/lib"
for abi in arm64-v8a x86_64; do
  dir="${NATIVE_ROOT:-$out}/$abi"
  if [[ -z "${NATIVE_ROOT:-}" ]]; then
    cmake -S "$src/cpp" -B "$dir" -G Ninja -DANDROID_ABI="$abi" -DANDROID_PLATFORM=android-28 \
        -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" -DCMAKE_BUILD_TYPE=Release \
        -DANDROID_STL=c++_static -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON
    cmake --build "$dir" --target jarvis -j3
  fi
  mkdir -p "$out/package/lib/$abi"
  "$ndk"/toolchains/llvm/prebuilt/*/bin/llvm-strip --strip-unneeded "$dir/libjarvis.so" \
    -o "$out/package/lib/$abi/libjarvis.so"
done
sed 's/<manifest /<manifest package="dev.abhilab.jarvis" /' "$src/AndroidManifest.xml" > "$out/AndroidManifest.xml"
# An optional preview ID lets a locally signed debug install keep its data and signing identity.
res="$src/res"
if [[ "${JARVIS_SIDE_BY_SIDE:-0}" == 1 ]]; then
  res="$out/preview-res"
  rm -rf "$res"
  cp -R "$src/res" "$res"
  sed -i -e 's/package="dev.abhilab.jarvis"/package="dev.abhilab.jarvis.briefings"/' \
      -e 's/android:name="\.MainActivity"/android:name="dev.abhilab.jarvis.MainActivity"/' \
      -e 's/android:label="J.A.R.V.I.S"/android:label="JARVIS Briefings"/' "$out/AndroidManifest.xml"
  sed -i 's/targetPackage="dev.abhilab.jarvis"/targetPackage="dev.abhilab.jarvis.briefings"/' "$res/xml/shortcuts.xml"
fi
"$bt/aapt2" compile --dir "$res" -o "$out/res.zip"
"$bt/aapt2" link -I "$sdk" --manifest "$out/AndroidManifest.xml" --min-sdk-version 28 \
    --target-sdk-version 35 --version-code 13002 --version-name 1.1.0-preview.2 \
    -0 gguf -A "$src/assets" -o "$out/base.apk" "$out/res.zip"
"$JAVA_HOME/bin/javac" -encoding UTF-8 --release 8 -classpath "$sdk" -d "$out/classes" \
    "$src"/java/dev/abhilab/jarvis/*.java
"$JAVA_HOME/bin/jar" cf "$out/code.jar" -C "$out/classes" .
"$bt/d8" --release --min-api 28 --lib "$sdk" --output "$out/package" "$out/code.jar"
cd "$out"
python3 - <<'PY'
from pathlib import Path
from zipfile import ZipFile
with ZipFile("base.apk", "a") as z:
    for f in sorted(Path("package").rglob("*")):
        if f.is_file(): z.write(f, f.relative_to("package"))
PY
"$bt/zipalign" -P 16 -f 4 base.apk aligned.apk
# Preview builds use a private local test certificate, never a production signing key.
if [[ ! -f preview.jks ]]; then
  "$JAVA_HOME/bin/keytool" -genkeypair -alias preview -keystore preview.jks -storepass android \
    -keypass android -keyalg RSA -keysize 3072 -validity 3650 -dname "CN=JARVIS Android Preview"
fi
"$bt/apksigner" sign --ks preview.jks --ks-pass pass:android --out JARVIS-Android-Preview.apk aligned.apk
"$bt/apksigner" verify --verbose --print-certs JARVIS-Android-Preview.apk
"$bt/zipalign" -c -P 16 4 JARVIS-Android-Preview.apk
"$bt/aapt" dump badging JARVIS-Android-Preview.apk | grep -E '^(package:|native-code|sdkVersion|targetSdkVersion|launchable-activity)'
sha256sum JARVIS-Android-Preview.apk
