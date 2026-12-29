# Phase 13 Android checkpoint

Work stays on `phase-13-android`, branched from `test-jarvis` at `a6ba3ba`. Desktop validation remains deferred.

- [x] Add the Android project, pinned model preparation and local inference engine.
- [x] Wire up the standalone HUD, microphone, speech output, encrypted chat and memory.
- [x] Implement confirmed Android actions, optional cloud vision and client-side pairing.
- [x] Add session pairing, dual consent and explicit sync. Test six TLS and storage scenarios with isolated data.
- [x] Build and sign the preview APK using tools/sdk-build.sh. Verify ABI, ZIP alignment and signatures.
- [x] Run native CPU inference, command unit tests and simulated Chromium checks.
- [x] Install the application on an Android 14 x86_64 emulator and verify the launcher activity opens.
- [x] Package separate Android instrumentation for the HUD, native queries, memory and local inference.
- [x] Reproduce the WebView 113 renderer failure in a software-emulated Android 14 image. Add native local recovery and test battery status and memory recall after an Activity restart.
- [x] Verify both local GGUF models through the host JNI runtime and check cancelled cloud uploads in the simulated HUD.
- [ ] Complete the inference test on Android, record the separate HUD result, verify the delivery copy and update the roadmap.

Resume from this branch. Run `python android/prepare.py` to restore the model. The Android module targets API 35 with NDK 27.2.12479018. Keep private keys, pairing credentials and model binaries out of Git.
