# J.A.R.V.I.S desktop visual briefings

The Windows HUD on the test-jarvis branch can present a topic while JARVIS speaks. It uses the existing wake word, speech recognition, Kokoro voice settings, SAPI fallback and interruption controls. Public lookups do not require another API key. The regular Windows assistant still uses its normal startup and OmniRoute configuration.

## First launch

1. Stop the old desktop process. With the virtual environment active, update the desktop branch and restart from the repository root.

   ```bat
   git switch test-jarvis
   git pull --ff-only origin test-jarvis
   python run.py
   ```

2. After sign-in, open **Briefings → Open briefing settings**. Enable **Online briefings** and check that **Speak responses** is on. The existing English voice and speed are used. For a British voice try **Daniel** and **0.96×**.
3. Close Settings. Click the purple waveform for continuous conversation. For one request, use the microphone, Alt+J or the normal wake word. You can also type in either composer. The examples under Briefings fill a draft.
4. Say a request in English. On a wide monitor use the full-screen button in the briefing toolbar. The speaker's current card is highlighted when playback starts. Select a thumbnail to inspect it, click the image to enlarge it, or use the arrows to review details. A quoted year or figure comes from the highlighted card.

## Two walkthroughs

| First conversation | Expected behavior |
| --- | --- |
| “Hey Jarvis, you up?” | The orb responds and JARVIS acknowledges you. After a wake-word activation you can simply ask “You up?” |
| “What do we know about Bruce Wayne?” | The top article can resolve to Batman. The overview, related images and dated details appear with narration. |
| “Go deeper into the films” or “The second one” | The next lookup uses the suggestions on the active board. Choices vary with the subject. |
| “That’ll be all, thanks Jarvis.” | The board closes and continuous listening pauses. The configured normal wake listener remains available. |

| Second conversation | Expected behavior |
| --- | --- |
| “Pull up images of Donkey from Shrek.” | The main picture and related results have labels and source links. |
| “Thanks Jarvis. Now Shrek.” | The subject changes and image mode stays active. |
| “Now tell me about the current economic state of Beijing.” | The board switches to dated reporting and separately labelled background. |
| “Property” or “AI firms” | JARVIS searches the selected topic for the same place. |
| “That will be all.” | The orb returns to standby. |

**Stop reading** silences the rest of the narration and keeps the board open. **Esc** closes the current overlay or briefing. **Pause** ends continuous listening. The existing wake-word interruption behavior applies during playback. Speak the dismissal during a listening turn. Full duplex still requires the verified Windows audio setup described in [the voice guide](phase-9.2-voice-interaction.md).

After a microphone or wake request, an enabled voice briefing can accept up to five immediate follow-ups. A silent timeout ends that handoff. In continuous mode the original listener owns capture. Short follow-ups refer to the last board for up to five minutes. Starting or switching a conversation, closing the board, disabling the setting or sending an unrelated request clears its context. Open file selections and authorization prompts take priority.

## Data and limits

- Online briefings are off by default. Recognized public topics, including “Who is…”, “Tell me about…” and “Explain…”, can be sent to English Wikipedia. Related previews use Wikimedia. Current affairs also use Google News. Avoid including private information in search terms.
- These lookups receive only the search terms and normal connection metadata. They do not use your notes, files, previous chats, screen or camera. The browser receives re-encoded raster previews. Source links open only on a click. Pressing a follow-up sends a fixed selector. Web text never becomes a desktop command.
- This is a live, temporary presentation. The briefing path does not append remote content to the model context, long-term memory or saved chats. Normal conversations and device commands retain their existing behavior.
- Article excerpts are selected and reordered from [Wikipedia contributors](https://en.wikipedia.org/wiki/Wikipedia:Copyrights) under [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/). Check the article and image credit for rights and context. Image results can be related subjects. A missing preview retains the source link.
- Reports are dated headlines from the past 30 days. Open the publisher link for context. News availability and relevance vary. If a current update cannot be verified, the HUD says so. Background figures can refer to older periods.
- English phrases drive this view. Normal Hindi chat and the existing voice settings continue to work separately.

## Validation

From the repository root, run the following with the development dependencies available.

```bat
python -m pytest -q
python tests\ui\phase11_smoke.py
python tests\ui\desktop_briefing_smoke.py
```

The first browser suite simulates desktop events. The second uses a real loopback Eel socket with isolated settings, source fixtures and simulated speech. Both use Playwright Chromium. See [browser setup](phase-11-ui.md#automated-coverage). They do not test the Windows audio devices.

- [ ] On Windows, check both conversations with actual wake detection, microphone, Kokoro playback and source loading.
- [ ] Try a spoken interruption and Stop during synthesis, then verify the next listening turn. Repeat with the network unavailable.
- [ ] Check the full-screen layout at the owner's display scaling, switching conversations and disabling online briefings.
