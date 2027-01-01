# J.A.R.V.I.S Desktop 1.0.0-rc1 · Windows x64

This is an unsigned release candidate for personal testing. It includes an installer, application code, local HUD assets and a Windows dependency lock. It needs **64-bit Python 3.11 with the Windows py launcher**, a webcam, microphone and internet for dependencies, model downloads and remote providers. It does not bundle Python, the machine learning weights or API credentials. Allow several GB of free space. If you already run the desktop checkout, update that checkout instead of installing a second copy.

## Fresh install

1. Verify the SHA-256 against the value provided separately with the release. Extract the whole ZIP into a short path. Run **Install.cmd** without elevation. The installer checks its payload, prepares an isolated environment under `%LOCALAPPDATA%\AbhiDevLab\JARVIS`, runs `pip check`, imports native modules, and tests Windows credential protection with dummy data. It opens the destination folder after success.
2. Run **Enroll.cmd** locally. It asks for permission before using the camera. Face enrollment stores samples and embeddings on this machine. Do not share those files or import an untrusted pickle. The first training run downloads model weights. The enrollment command skips existing profiles. A blank or failed enrollment does not create a working login.
3. Run **JARVIS.cmd** from that folder. It opens a local browser window. Sign in, then choose **Settings → AI connections**. Use **Chat** for conversation and **Vision** for images. Configure and test them independently. See [connection setup](docs/desktop-connections.md). The first voice run can download speech assets. A network provider may receive conversation context. Only approve sharing non-sensitive visuals.
4. For a shortcut, right-click **JARVIS.cmd**, select **Show more options → Send to → Desktop (create shortcut)**. MongoDB is optional for chat history. Android, ADB and the legacy device startup batch file are outside this package.

Windows protects the new connection profiles under `data\providers`. Environment files remain private plaintext. Voice fallback is off by default for new installations. Only enable it deliberately with a private phrase, bearing in mind that the speech recognition fallback uses a remote service. Keep face authorization for sensitive operations. The legacy Porcupine 1.9.5 package is pinned for keyless wake-word compatibility and is no longer supported upstream.

## Existing source checkout

From the Desktop checkout in Command Prompt, with the application closed, confirm that the branch is `test-jarvis`. Keep your local settings and data. Resolve any pending merge before updating.

```bat
git status -sb
git fetch origin
git merge --ff-only origin/test-jarvis
envjarvis\Scripts\activate
python -m pip install -r requirements.txt
python -m pip check
python run.py --find-vision
python run.py
```

The optional finder sends up to four synthetic test images to models labelled free and stops at the first correct result. Requests can use quota. It never changes the model, captures the desktop or opens a camera. Select the successful ID in Settings. Skip this step if using a provider without free labels. Keep the Android checkout separate.

## Recovery and updates

- The launcher permits one managed session per installation and rotates lifecycle logs in `data\desktop.log` at 128 KB, retaining three backups. It does not copy terminal output into these logs. Console output and personal databases can still contain sensitive information.
- An interrupted session leaves a marker. On the next launch JARVIS skips automatic listening, gateway startup and device setup while still requiring sign-in. It does not replay commands. Close the recovery session cleanly to restore normal startup. To request it manually run `JARVIS.cmd --safe-mode` or `python run.py --safe-mode`.
- Make a private backup with JARVIS closed. Include `.env`, `data`, `jarvis.db`, and the face samples and trainer directories. Windows-protected keys may need reentry after migration. Never add personal material to Git.
- To upgrade a managed installation, close the app and run the next extracted installer. It stages a fresh runtime, preserves user data and rolls back file replacements on a handled installation failure. Previously installed runtime folders remain for recovery. A power loss during setup may require running setup again. Source checkouts are independent.
- To uninstall the managed copy, close it, back up any data you want, remove its shortcut and delete only the managed application folder. User-wide ML caches and MongoDB remain separate.

## Build and validation

From a Git checkout, run the following with development dependencies available. The builder uses staged Git bytes, so stage intended changes before building. The browser fixtures require Playwright and Chromium. `CHROMIUM_PATH` can point to a system Chromium executable.

```bat
python -m pytest -q
python tests/ui/phase11_smoke.py
python tests/ui/desktop_briefing_smoke.py
python tools/build_desktop.py
```

The ZIP and its SHA-256 file appear in `dist`. Run `python -I setup.py --verify-only` from an extracted archive to check the manifest without installing. This checks consistency, not publisher identity. Regenerate the Windows lock with `uv pip compile requirements.txt --python-platform windows --python-version 3.11 -c tools/windows-constraints.txt -o requirements-windows.lock --no-header --no-annotate` when updating dependencies. Review changes before release.

**Release gates** include a clean Windows install and upgrade, sign-in, DPAPI save and reload, provider tests, [voice, camera and screen checks](docs/phase-9-windows.md), [briefings](docs/desktop-briefings.md), [HUD walkthrough](docs/phase-11-ui.md), and recovery after a controlled exit. Keep the deferred Phase 8 owner checks open. A passing simulation alone does not close these items.
