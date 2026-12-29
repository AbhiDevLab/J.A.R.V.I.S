# Phase 13 Android checkpoint

Work stays on `phase-13-android`, branched from `test-jarvis` at `a6ba3ba`. Desktop validation remains deferred.

- [x] Add the Android project, pinned model preparation and local inference engine.
- [ ] Wire up the standalone HUD, microphone, speech output, encrypted chat and memory.
- [ ] Implement approved phone actions, optional PC pairing and explicit sync.
- [ ] Build and verify the APK, run regression checks and update the roadmap.

Resume from this branch. Run `python android/prepare.py` to restore the model. The Android module targets API 35 with NDK 27.2.12479018. Keep private keys, pairing credentials and model binaries out of Git.
