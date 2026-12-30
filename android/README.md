# J.A.R.V.I.S for Android

Phase 13 lives on `phase-13-android`. The phone runs its own assistant. A Windows PC, ADB, MongoDB, OmniRoute and an API key are all optional. This is an Android application with native services, a packaged WebView HUD and a C++ CPU inference engine.

## Install and try it

1. Use the signed preview APK on a 64-bit ARM or x86-64 device running Android 9 or later, with an up-to-date Android System WebView. Allow about 400 MB of free space for the basic installation and first model extraction. A larger model takes additional space.
2. Open the APK from Files. If Android asks, grant installation permission to that source for this install and turn it back off afterwards. This build uses a preview signing certificate. The **JARVIS Briefings** preview installs alongside the regular **J.A.R.V.I.S** app. Each has its own local storage and permissions. Keep your original app installed. To update the original in place, use the same signing key you used for that install.
3. Start J.A.R.V.I.S. Try **Check battery**, **Calculate (45 + 5) × 2**, **Remember that my name is Abhi** and **What is my name?** with Wi-Fi and mobile data off.
4. Start a new chat and ask **What is the capital of France?** The first open-ended question unpacks and verifies the bundled model. The local model can give incorrect or incomplete answers. English works best.
5. Tap the microphone for a single question or the waveform for hands-free conversation. Tap Stop or say **Stop listening** during a listening turn. On-device recognition needs Android 12+ and a supported installed recognition service and language pack. If these are unavailable you can keep typing or opt into **Allow system recognition**, which may send audio to the system provider. Install offline English or Hindi speech voices for playback.

The Android speech engine uses device voices. It does not require desktop Kokoro or a Picovoice access key. Listening is foreground-only and alternates between listening and speaking. There is no always-on background wake word. Android handles microphone permission when first requested. A missing or denied service leaves typed chat available.

### Try it on a phone or in Android Studio

The same APK works on a 64-bit ARM phone and an x86-64 Android emulator. To check the exact download in Windows PowerShell, use the command below and compare the result with [the preview checksum](CHECKPOINT.md). Change the path if you saved the file elsewhere.

```powershell
Get-FileHash -Algorithm SHA256 "$env:USERPROFILE\Downloads\JARVIS-Briefings-1.1.apk"
```

- **Phone** · Download directly or transfer the APK with USB file transfer. Open it in Files, install it, then launch J.A.R.V.I.S. No USB debugging or desktop setup is needed. See [Android installation guidance](https://support.google.com/pixelphone/answer/7391672).
- **Emulator** · In Android Studio, open Device Manager and start a 64-bit virtual device such as Pixel 7 API 34 x86-64. Wait for its home screen. [Drag the APK onto the emulator screen](https://developer.android.com/studio/run/emulator-install-add-files) and open J.A.R.V.I.S from the app drawer. You can install the preview without importing the source project.
- **Testing** · Start with typed commands. Speech services, voice packs and camera hardware vary by emulator image. Use a phone for realistic voice and camera checks.

### If Android WebView fails

If the renderer fails, is missing or stalls during startup, JARVIS opens its native **Local chat** screen. If Android closes the whole app during WebView initialization, open JARVIS again. A saved startup marker allows the next launch to avoid that WebView. You can also long-press the launcher icon and select **Local chat** on launchers that support shortcuts.

Local chat shares the encrypted conversations and notes. It offers typed questions, single-turn speech, offline model answers, battery status, time, date and confirmed phone actions. Tap a reply to hear it. **Menu** lets you reopen or delete chats, manage memories and choose speech settings. Local chat never uses the optional cloud AI providers. Update Android System WebView through your phone’s usual app store and tap **Retry HUD** for the full interface, including hands-free conversation, model import, cloud photos and PC pairing.

## Controls

- **Assistant** accepts voice or text. Stop cancels local generation or audio. A network request you have already approved may still finish on the provider.
- **Chats** searches saved messages and reopens conversations. Use the new chat icon for a fresh context. Individual chats can be deleted.
- **Memory** lists explicit notes you can add or forget. Relevant notes can be used by the local model. A forgotten fact may still appear in an old conversation until that conversation is removed.
- **Settings** changes speech language, playback and speed. You can manage the model, clear chats and memory, unpair a PC or remove a provider key separately.
- **Phone actions** require a confirmation tap. Try **Open Camera**, **Set an alarm for 7:30 am**, **Set a timer for 5 minutes**, **Navigate to Delhi**, **Open Wi-Fi settings**, **Open Calculator**, **Search for Android Studio** or **Dial 12345**. App names must resolve to a unique launcher label. The dialer opens for review. Android and the destination app control the final result. JARVIS has no shell, silent call, arbitrary URL or accessibility automation interface.

## Visual briefings

Use the full HUD with internet access. Select **Briefings → Enable briefings → Continue**, or enable **Online briefings** in Settings. You can also wait for a visual request to prompt you. No cloud AI account or desktop server is needed.

Tap the glowing orb once for a hands-free conversation. Speak when the ring shows **Listening**. Wait for each spoken reply to finish. A microphone tap accepts a single turn. Typed requests work too. **Listen** replays the briefing. The waveform starts hands-free mode from an existing chat.

| Try saying | What to look for |
| --- | --- |
| “Hey Jarvis, you up?” | A spoken acknowledgement, then the listening ring returns. |
| “What do we know about Bruce Wayne?” | An illustrated overview from the best matching article. The highlighted card follows narration. |
| “Films” or “the second one” | A new search for the selected suggestion. Available choices depend on the article. |
| “Pull up images of Donkey from Shrek.” | A top match plus related previews. Tap a thumbnail or enlarge the main picture. |
| “Thanks Jarvis. Now Shrek.” | Image mode stays active while the subject changes. |
| “Now tell me about the current economic state of Beijing.” | Dated headlines with publishers when available, then separate background information. Try “Property” or “AI firms”. |
| “That’ll be all, thanks Jarvis.” | The app stops listening, keeps the conversation in Chats and returns to the idle orb. |

Tap Stop to interrupt speech. Use the arrows to browse. **More** continues the article when unread sentences are available. The close button returns to a text transcript with source links. Related-image previews may show a different subject, so check the caption. Voice quality depends on installed Android voices. These visual requests use English. Native recovery chat keeps its offline controls and omits the visual interface.

With online briefings enabled, the assistant sends recognized subjects, including subjects following “Who is…”, “Tell me about…” and “Explain…”, to English Wikipedia and retrieves image previews from Wikimedia. Current-affairs requests also send search terms to Google News. Avoid including personal information in topics. Switch off **Online briefings** to stop public lookups. The online lookup does not include saved notes, prior messages or attachments. Standard chat, optional system recognition, cloud AI and PC sync retain their own settings.

Source services can return no results, rate-limit traffic or be offline. Headlines cover the last 30 days. They are leads to check, and background statistics may be older. The display flags missing recent coverage. Open a source after confirmation to inspect the original. Article excerpts are selected and reordered from [Wikipedia contributors](https://en.wikipedia.org/wiki/Wikipedia:Copyrights) under [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/). Image rights vary. **Credit** opens the file information when available. Chat storage keeps answer text and article links. Image bytes stay out of history, and source-link metadata stays out of AI requests and PC sync.

## Models and photos

SmolLM2 135M Instruct Q4_K_M ships inside the APK. Local chat uses up to six recent messages and three matching notes within a limited context window. It runs on the phone CPU with a limit of 224 generated tokens. To use the larger model, download [Qwen2.5 0.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf), then select **Settings → Import model**. The importer checks the expected SHA-256 digest and keeps the bundled fallback. **Use bundled model** removes the imported copy. License notices are included in Settings and [the assets directory](app/src/main/assets/licenses).

Optional cloud chat accepts your own exact model ID and API key for OpenAI, Gemini or OpenRouter. Enable **Ask cloud for chat** for online questions. The photo button lets you choose a screenshot, an image or a camera thumbnail and requires a compatible vision provider even if normal chat stays local. Each upload shows a confirmation. It includes your prompt, up to eight recent messages and the selected image if present. Start a fresh chat to omit earlier messages. Provider fees and retention rules can apply. A photo is not saved in JARVIS history. The question and response are saved. The camera or picker app may keep its own copy.

The Android app keeps keys, pairing data and chat state in separate encrypted files with Android Keystore AES-GCM. Backup is disabled. Local retention is capped at 40 chats, 100 messages per chat, 100 notes and about 1.5 million serialized message characters. Old messages can roll off before the per-chat limits. Android blocks screen captures of the assistant. Copying text explicitly places it on the system clipboard.

## Optional PC pairing

On your own private LAN, find the PC's IPv4 address using `ipconfig`. Run the following from the repository root in a Python 3.11 environment. Replace the example address with your own.

```bat
python -m pip install -r android\desktop\requirements.txt
python android\desktop\pair.py --host 192.168.1.20
```

1. The helper binds to that private IPv4 address on TCP port 8743. If prompted, restrict firewall access to the private LAN. Keep the terminal open. Never forward this port to the internet.
2. Privately copy the indicated `jarvis-pair.json` to your phone, for example over USB. It contains a secret. Avoid email, shared drives and Git. Select **Settings → Import pairing file**, check the displayed address and approve. Delete the transferred copy. Only import a file generated on your own PC.
3. Use **Sync now** or ask **Open Calculator on my PC**. Both the phone and computer must approve the request. Type `yes` at the PC within 55 seconds. Only Calculator, Notepad and Explorer can be launched on Windows.
4. The helper uses a per-run TLS certificate trusted through the imported file and a random bearer token. Credentials expire after 12 hours. Ctrl+C stops the server. Unpair removes the phone copy. Generate and import a new file for the next session.

Sync copies up to 20 recent conversations with up to 40 messages each and 50 notes. It merges by ID and retains separate copies. The phone caps imported messages at 4,000 characters. Oversized exchanges above 2.5 MB may fail. Deletions do not propagate, so a later sync can restore previous content. The normal helper keeps a local, **unencrypted SQLite** archive in `~/.jarvis-mobile/synced.sqlite`. Use it only with your own devices. Stop the helper before removing an archive.

To also include desktop JARVIS data, use the desktop virtual environment from the repository root and add `--desktop-data`. This uses a separate `desktop.sqlite` archive, reads active semantic notes and imports mobile notes through the desktop memory policy. When MongoDB is configured, it imports paired user/assistant turns from phone-originated chats into mobile conversations and copies recent desktop conversations to the phone. Replies to imported PC chats do not overwrite original MongoDB conversations. The desktop store, synced archives and phone have separate retention policies. No automatic background synchronization runs.

## Build

The Android project is self-contained in this directory. Use a JDK 17 or 21, Android SDK platform 35, build tools 35.0.0, NDK 27.0.12077973, CMake 3.22.1 and Python 3.11. The first build requires internet access for Gradle, the pinned model and pinned llama.cpp source. Set `ANDROID_HOME` and `JAVA_HOME` or configure Android Studio. From the project root on Windows run

```bat
git fetch origin
git switch phase-13-android
git pull --ff-only origin phase-13-android
cd android
python prepare.py
gradlew.bat :app:assembleDebug
```

Open the `android` directory in Android Studio or install `app\build\outputs\apk\debug\app-debug.apk`. Run preparation before building even from the IDE. For your existing debug build, use `gradlew.bat :app:installDebug` with the emulator running and the same debug key. Set `JARVIS_MODEL_FILE` to an already downloaded matching GGUF for an offline model copy.

The distributed preview uses the SDK command-line build on Linux. With the same SDK, CMake, Ninja and the JDK on PATH, run from this directory

```sh
bash tools/sdk-build.sh
python3 tools/check-package.py
```

For a parallel installation run `JARVIS_SIDE_BY_SIDE=1 bash tools/sdk-build.sh` instead. This sets the preview package to `dev.abhilab.jarvis.briefings` and updates the app label and local chat shortcut in the build directory. Gradle and the default SDK build keep `dev.abhilab.jarvis`. Use the default package for instrumentation.

Both builds write `build/standalone/JARVIS-Android-Preview.apk`. The parallel download is renamed `JARVIS-Briefings-1.1.apk`. The script generates an ignored local preview keystore, signs the APK and verifies its signature and ZIP alignment. Keep that key private. Use a separately managed release key for distribution. The source tree excludes models, credentials and generated builds.

## Verification

Run these from the Android project directory. The browser tests use a simulated Android bridge. The TLS tests use loopback connections, a temporary memory database and a mock MongoDB collection.

```sh
node --test tests/brain.test.js tests/brief.test.js
bash tools/check-commands.sh
python -m pip install -r desktop/requirements.txt playwright
python -m playwright install chromium
python tests/hud.py
python tests/pair_checks.py -v
```

To check native inference on a Linux host with a JDK, CMake 3.25+ and Ninja, run

```sh
python3 prepare.py
cmake -S app/src/main/cpp -B build/host -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/host --target jarvis -j3
javac -d build/host app/src/main/java/dev/abhilab/jarvis/LocalModel.java tests/NativeSmoke.java
java -Djava.library.path=build/host -cp build/host dev.abhilab.jarvis.NativeSmoke app/src/main/assets/local.gguf
```

For Android instrumentation use a **fresh disposable emulator** with no provider or personal data. The smoke test writes a test conversation and memory. Use the same preview signing key for both APKs. The instrumentation package is only for testing.

```sh
bash tools/build-smoke.sh
adb install -r build/standalone/JARVIS-Android-Preview.apk
adb install -r build/standalone/smoke/test.apk
adb shell am instrument -w -r dev.abhilab.jarvis.smoke/.Smoke
```

The expected result is `result=PASS` for the full HUD or `result=PASS (native recovery)` if Android WebView fails. The second result verifies only the native path. Add `-e quick true` before the component name to skip inference. Use `-e local true` to exercise the launcher shortcut explicitly. See [the checkpoint](CHECKPOINT.md) for observed results and remaining physical-device checks.
