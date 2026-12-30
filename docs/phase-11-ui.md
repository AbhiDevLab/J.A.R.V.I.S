# Phase 11 desktop interface

The [desktop visual briefings](desktop-briefings.md) extend the HUD with illustrated answers, contextual voice follow-ups and source links.

All eight original interface changes are implemented on `test-jarvis`. The Windows walkthrough below is still open.

![JARVIS home screen with the animated orb, three draft shortcuts and the voice controls](phase-11-hud.jpg)

The screenshot shows the desktop interface in Chromium with a simulated connection. It contains no live user data.

## Using the interface

| Action | Control |
| --- | --- |
| Draft a request | Select **System resources**, **Find a file** or **Read my screen**. Edit the text before sending. |
| Send a typed request | Press **Enter** or select the arrow. If the desktop fails to confirm the result, check what happened before resending. |
| Speak once | Use the microphone or **Alt+J** after signing in. |
| Listen continuously | Select the purple waveform. Select **Pause** or the active waveform to stop. |
| Read a long reply | Scroll within the response. Use **Copy response** for the whole answer or **Copy code** for a single block. |
| Continue a chat | Open **History** and search the titles of the 20 most recent saved conversations. |
| Start a fresh conversation | Select **+** or **New conversation** in History. Closing a chat with **Esc** returns home and keeps the current conversation active. |
| Return to the previous view | Press **Esc** to close the current panel, dismiss a notification or leave a response. |

Settings save one change at a time. An unreadable settings file disables editing until a successful reload. If a save is unconfirmed, reload to check the persisted value. Offline conversation storage shows a retry option. JARVIS never resends a desktop command automatically from the interface.

## Automated coverage

Run `python -m pytest -q` for the normal suite, including [the storage checks](../tests/test_phase11_ui.py). The [optional Chromium checks](../tests/ui/phase11_smoke.py) use simulated authentication, voice and command events. They never start the Windows assistant or access a microphone, camera or live model.

To run the browser checks in a development environment, use the project root.

```shell
python -m pip install playwright
python -m playwright install chromium
python tests/ui/phase11_smoke.py
```

The desktop app itself does not require Playwright or Node. The [local frontend dependencies](../www/assets/vendor/) are jQuery Slim 3.6.4, Marked 15.0.12 and DOMPurify 3.5.2, with their licenses. The interface loads without a CDN. Models, provider requests and other services retain their existing network requirements.

## Deferred Windows walkthrough

- [ ] Start JARVIS normally. Check camera preview, sign-in, a denied attempt and successful recovery with the configured authentication options.
- [ ] Resize and maximize the window. Check Windows display scaling, keyboard focus, high contrast and reduced motion. With a screen reader, verify status announcements, panel navigation and focus return.
- [ ] Send a typed request and use the microphone. Check that a long response stays readable after speech finishes. Try copying a code block and dismissing the answer.
- [ ] Start and pause hands-free mode in both message bars. Switch chats, continue one and start a fresh conversation.
- [ ] Change a voice setting and restart. Verify persistence, screen and camera opt-ins and the existing confirmation flow. Test recovery with history storage unavailable.
- [ ] Check CPU usage while idle, minimized and in a dialog. Confirm the orb resumes smoothly when visible again.

Record the final checkpoint only after these live checks. The [Phase 9 device checklist](phase-9-windows.md) remains separate.
