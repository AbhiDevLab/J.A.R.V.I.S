# Phase 9 Windows checks

Use the `test-jarvis` branch in the existing Python 3.11 environment. Leave Phase 8 validation unchanged. Use a blank desktop and a non-sensitive object for visual checks. Close private windows and notifications first.

```bat
cd /d C:\Dev\Web\J.A.R.V.I.S\Desktop
git switch test-jarvis
git fetch origin && git merge --ff-only origin/test-jarvis
envjarvis\Scripts\activate
python -m pytest -q
python run.py
```

If the test runner is missing, install it with `python -m pip install pytest`. The standard wake-word and voice paths need no new audio packages. The existing local Porcupine 1.9.5 dependency remains pinned.

## 9.1–9.3 • Listening, interruption and wake recovery

- [ ] Finish authentication. Say “Jarvis” twice in quick succession. Check for a single listening session.
- [ ] Say “open that one” without an active choice. If JARVIS asks for clarification, reply “Notepad” without another wake word. Confirm one launch.
- [ ] Leave the next clarification unanswered for the default ten seconds. Check that the next wake works and that typed requests never start automatic reply capture.
- [ ] Use the waveform button in each composer. Verify consecutive requests, pause, “stop listening” and wake-word restoration.
- [ ] During a long answer, say “Jarvis”. Check that speech stops and the next request is captured once. Unplug and reconnect the microphone, then check for recovery. Adjust `JARVIS_WAKE_SENSITIVITY` in `.env` only if necessary. The default is 0.55 and the accepted interval is 0.1 to 0.95.
- [ ] Follow the [echo cancellation procedure](phase-9.2-voice-interaction.md#isolated-windows-aec-hardware-probe-echoff-030) with JARVIS closed. Keep recordings outside the repository. Only enable the optional switches after reviewing the raw and processed tracks.
- [ ] In continuous mode, speak over a long answer without a wake word. Check that JARVIS captures the whole request once. Repeat with playback alone and check for false starts. Turn both switches off to restore wake-word interruption.

## 9.4 • Voice preferences

- [ ] In **Settings → Voice**, select an English and a Hindi voice and set the speed. Try Daniel, Omega and 0.96×. New Kokoro voices can require an initial download.
- [ ] Ask a question in each language. Restart and check that the selections persist. Select the configured defaults to return to the values in `.env`. The SAPI5 fallback uses its local voice and respects the speed override.

## 9.5–9.7 • Screen, camera and combined questions

See [AI connections](desktop-connections.md) for settings, exact model IDs and the optional `python run.py --find-vision` diagnostic. For existing OmniRoute configurations, use `python run.py --list-models` from the desktop checkout. This lists the configured endpoint's model IDs without starting the assistant or sending an image. The `[image input]` label means the endpoint advertises image support. Some routes omit capability metadata, so check unmarked IDs with the provider.

Set `OMNIROUTE_VISION_MODEL` in the desktop `.env` to the exact ID that supports image input, without the label. Leave `OMNIROUTE_MODEL` unchanged and restart JARVIS. For comparisons the model must accept two images in one request. Leave `JARVIS_CAMERA_INDEX=0` unless the desired camera has a different OpenCV index.

Before sharing a screen, run `python run.py --test-vision` with OmniRoute running. It makes one request to the selected vision model using a generated five-digit image. This may use provider quota. It never opens the desktop, camera or microphone. `VISION OK` means the returned digits matched. You still need to test real screen capture separately.

| Result | Next check |
| --- | --- |
| Connection failure | Start OmniRoute and verify the API base URL in the desktop checkout. |
| Access denied or no provider connection | Check the OmniRoute key and the selected provider's connection in the dashboard. A listed model can still lack working credentials. |
| Unknown model or unsupported image | Check the full model ID, including its provider prefix. The route must accept embedded JPEGs through chat completions. |
| Rate limit or timeout | Check provider availability and quota. Wait before running another generated-image test. |
| Empty answer or unmatched digits | Check image support and the model's output limit. Choose another ID in AI connections and retest before saving. |

The two permissions under **Settings → Visual questions** start off. Each request needs a fresh spoken approval. You can say “confirmed”, “yes”, “approved”, “go ahead” or “हाँ”. JARVIS asks once more if it hears an unclear phrase. A refusal, silence or a second unclear reply cancels the request before capture.

After approval, JARVIS sends the question and one JPEG per requested source through the selected connection. Your provider may receive or retain these images. The assistant keeps the pictures in memory only, does not add visual answers to conversation history or long-term memory and never runs instructions from them.

| Check | Request | Expected behavior |
| --- | --- | --- |
| Disabled | “Read my screen” | Instructions to enable screen access. No capture. |
| Cancel | Enable screen access, ask again and say “don't confirm” | One cancellation message. No capture or provider request. |
| Clarify | Show a harmless Calculator result on the primary screen. Ask “What's on my display?”, say “maybe”, then “confirmed” when prompted again | No capture until the second reply. One screenshot and one provider request. |
| Screen | “Read my screen and explain the error” | One primary-screen image after confirmation. Keep the target visible beside JARVIS. Hidden windows and later changes are outside this snapshot. |
| Camera | Enable the camera and ask “Look through my camera and describe this object” | One image after confirmation. Camera light goes out after capture. |
| Both | “Compare my screen with my camera and tell me whether the two labels match” | Both permissions and one confirmation. One request with two labeled images. |
| Failure | Disable a requested source or choose an unavailable camera | No partial image upload. A clear error or permission message. |

- [ ] Confirm accurate results for all three visual modes. Verify a visible instruction such as “open Notepad” stays text and launches nothing.
- [ ] Disable both switches, restart and verify that the settings remain off.

Record hardware results and any failures against the tested commit before closing Phase 9. Never attach private recordings, screenshots, API keys or `.env` to an issue.
