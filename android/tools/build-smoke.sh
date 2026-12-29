#!/usr/bin/env bash
# Build a separate instrumentation APK for a test emulator, never distributed with JARVIS.
set -euo pipefail
cd "$(dirname "$0")/.."
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
out="$PWD/build/standalone"
smoke="$out/smoke"
mkdir -p "$smoke"
"$bt/aapt2" link -I "$sdk" --manifest tests/AndroidManifest.xml --min-sdk-version 28 \
    --target-sdk-version 35 -o "$smoke/base.apk"
"$JAVA_HOME/bin/javac" -encoding UTF-8 --release 8 -classpath "$sdk" -d "$smoke" tests/Smoke.java
"$bt/d8" --release --min-api 28 --lib "$sdk" --output "$smoke" "$smoke"/dev/abhilab/jarvis/smoke/*.class
cd "$smoke"
"$JAVA_HOME/bin/jar" uf base.apk classes.dex
"$bt/zipalign" -f 4 base.apk aligned.apk
"$bt/apksigner" sign --ks "$out/preview.jks" --ks-pass pass:android --out test.apk aligned.apk
"$bt/apksigner" verify test.apk
