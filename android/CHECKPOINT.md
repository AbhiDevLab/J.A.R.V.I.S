# Phase 13 Android checkpoint · 29 December 2026

Android work lives on `phase-13-android`. The desktop base is `a6ba3ba41aa5817e810bc1b738b4ba520e97cc6c` on `test-jarvis`. Desktop validation is unchanged.

## Android preview 1.0.0-preview.1

| Item | Verified value |
| --- | --- |
| Build source | `e4f65d5a8a3be27905ce66db3aa30f1f8087b3b2` |
| Android package | `dev.abhilab.jarvis` · version code 13001 |
| Platform | Android 9+ (API 28), target 35, arm64-v8a and x86_64 |
| APK | `JARVIS-Android-Preview.apk` · 115,811,570 bytes |
| SHA-256 | `f9ee17f6ed1c7a02cbd11908f7fb1018e23060d67627ae630a57ca3da8ce138f` |
| Preview signing certificate SHA-256 | `fd7fd37e19755ba0b560a8141ca8b85886a9370bdafe90d324bcb4edad1eb1b4` |

The distributed preview uses an SDK command-line build. The signing key and model files are excluded from source control. Rebuilding with a fresh test key produces a different signature and checksum. The Gradle build could not resolve downloads in this environment and remains unverified.

## Saved work

| Revision | Scope |
| --- | --- |
| `70f8467` | Android project and initial implementation |
| `c84f591` | Standalone Android preview build |
| `48e87fb` | Consent-based PC helper, bounded storage and mobile tests |
| `6dfdcf2` | Android WebView recovery and native offline chat |
| `e4f65d5` | Persistent startup recovery, launcher shortcut, native controls and package verifier |

## Observed tests

- [x] Six Node tests for math, direct intent routing, explicit memory, untrusted sync content and large histories.
- [x] Six Python tests with real loopback TLS, temporary SQLite and mocked MongoDB. They cover untrusted certificates, rejected credentials, confirmation, invalid roles, rollback and repeated merges.
- [x] Sixteen native phone command cases running on a JVM, with no external app launches.
- [x] Chromium HUD at five viewport sizes with a simulated phone bridge. Checks include permission denial, hands-free turn taking and stop, navigation, memory, sync, deletion, cancelled cloud and photo requests, and inert text rendering.
- [x] SmolLM2 and optional Qwen2.5 checksums and host CPU JNI inference. Both models answered Paris.
- [x] Signed package verification for the delivered copy, including embedded model, UI assets, ABI targets, 16 KB ELF segment alignment, ZIP alignment and APK v3 signature.
- [x] Earlier Android 14 x86-64 development run with WebView 113. After the renderer failed, native chat passed the battery query, encrypted memory recall after activity restart and offline model inference. The bundled model answered Paris. An additional run with WebView 133 aborted inside the WebView library. This led to the startup marker and launcher shortcut.
- [x] Rechecked the signed preview against the source assets, model hash and package verifier. The Android 14 software emulator repeatedly restarted its system service while Android was loading its permissions controller. JARVIS had not launched. This run gives no result for the app.
- [ ] Finish testing the exact preview APK on Android. The Android 9 x86-64 software emulator booted and the APK installation was requested. Do not count a pending installation as a passing run.

## Resume and acceptance

Use [the Android build and test guide](README.md) from the branch head. The app runs without the desktop environment. Keep pairing files private.

- [ ] On a physical ARM64 phone, test cold launch in airplane mode, HUD and Local chat, rotation, activity restart, stopping inference, long replies, low storage and backgrounding.
- [ ] Test microphone permission recovery, English and Hindi packs, read-aloud, foreground hands-free mode, headset routing, Stop and leaving the app.
- [ ] Exercise app, timer, alarm, map and dialer handoffs. Check both confirmation and cancellation.
- [ ] With an owner-configured provider, try a cloud question, a screenshot, camera preview, a cancelled upload and key removal.
- [ ] On a private LAN, verify pairing, approval and rejection at the PC, optional live MongoDB integration, session revocation and unpair.
- [ ] Before store publication, choose a durable release signing identity and complete device, policy and release validation.
