# Phase 13 Android checkpoint

Work stays on `phase-13-android`, branched from `test-jarvis` at `a6ba3ba`. Desktop validation remains deferred.

- [x] Add the Android project, pinned model preparation and local inference engine.
- [x] Wire up the standalone HUD, microphone, speech output, encrypted chat and memory.
- [x] Implement confirmed Android actions, optional cloud vision and client-side pairing.
- [ ] Finish desktop helper and explicit sync.
- [x] Build and sign the preview APK using tools/sdk-build.sh. Verify ABI, ZIP alignment and signatures.
- [x] Run native CPU inference, command unit tests and simulated Chromium checks.
- [ ] Finish emulator checks, verify the final artifact, document and update the roadmap.

Resume from this branch. Run `python android/prepare.py` to restore the model. The Android module targets API 35 with NDK 27.2.12479018. Keep private keys, pairing credentials and model binaries out of Git.
