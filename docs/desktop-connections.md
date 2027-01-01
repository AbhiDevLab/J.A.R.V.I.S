# Chat and vision connections

On the desktop branch, sign in and open **Settings → AI connections**. Choose **Vision** or **Chat**. Each has its own provider, model and key. Changing Vision leaves conversation, memory and interpretation on the existing chat connection. Changing Chat applies to all three, including their history and context. Review a provider’s data policies before enabling it.

## Recover from an HTTP 404 or 503

The OmniRoute dashboard's model check uses a short text prompt. Image handling can fail on the same route. A 404 can mean an unknown model, an incorrect API base path, or no compatible image endpoint. A 503 indicates an unavailable service. Only the upstream logs can pinpoint the failing layer. A successful spoken confirmation only approves capture and delivery.

1. Start your gateway if you use one. In **Vision**, select the provider and check the API base. A gateway uses its own key. A direct connection needs the upstream provider’s key.
2. Click **Load models**. Choose one of the exact identifiers returned for that endpoint. Some OmniRoute installations list reasoning variants with suffixes such as `:free-none`. Copy the entire ID including the suffix if listed. Do not append a suffix yourself. Unlabelled entries have no advertised image capability.
3. Choose **Test vision**. The selected server receives a synthetic JPEG with random digits. A match verifies one image round trip. This test uses no chat, screen, webcam or microphone. It may use quota. Only use a provider you trust.
4. Choose **Save connection** after the test succeeds. The next request uses it immediately. Confirm screen access is on in **Preferences**. With only a harmless example visible, ask “What’s on my display?” and approve. A combined screen and webcam request needs a separate two-image test.
5. If listing is unavailable, enter the exact model manually. For a repeated 404, compare the gateway’s request log with the selected provider and model. For a 503, check availability and retry later. If the gateway repeatedly fails, a direct OpenRouter connection for Vision can bypass that gateway without changing Chat. Use the direct model slug, for example `particle-ai/particle-1:free` **only if listed**, with your OpenRouter key. Never post your key, full environment or image payload in a bug report.

A failed live request is never resent by JARVIS. Routing inside a third-party gateway is controlled by that gateway. The owner must approve each new capture. A screen image can include notifications and secrets.

## Command Prompt diagnostics

Run in the activated desktop environment. None of these launch the HUD or alter the saved connection.

```bat
python run.py --list-models
python run.py --test-vision
python run.py --find-vision
```

The first command lists the Vision endpoint. The second tests its current exact ID. The third makes at most four generated-card requests to different listed image models explicitly labelled `:free` or a recognized reasoning variant. It stops at the first match, or on HTTP 401, 402 or 429. The label is a filter, not a billing guarantee. Check gateway pricing and account limits. No configuration is changed automatically. Select the winning ID and save in Settings. An empty shortlist can mean incomplete model metadata. You can still use **Test vision** for an explicit ID.

## Configuration and keys

| Provider | API base | Model namespace |
| --- | --- | --- |
| OmniRoute | `http://localhost:20128/v1` by default | Gateway ID including route prefix |
| OpenAI | `https://api.openai.com/v1` | Direct model ID |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | Gemini OpenAI compatibility ID |
| OpenRouter | `https://openrouter.ai/api/v1` | Direct vendor/model slug |
| Custom | HTTPS or loopback HTTP | OpenAI-compatible chat completions ID |

**Test connection** sends a short chat-only prompt once. For regular chat, a fallback can run after transient failures on the same provider. No fallback is applied to images. The API base excludes `/models` and `/chat/completions`. Redirects are blocked. Local custom servers may omit the key.

New secrets entered in Settings are protected using Windows DPAPI in the current account and stored under `data/providers/`. The bridge returns only key presence. A blank key retains the current credential for the same provider and endpoint, or uses a matching environment key. Changing the endpoint does not transfer a stored key. **Restore environment defaults** removes the chosen role’s saved connection and stored key. Files copied from another user or computer may not decrypt. Secure save fails closed if DPAPI is unavailable. Never commit private data.

Saved role settings override the environment. For an unsaved role, operating-system variables take precedence over the root `.env`. Existing OmniRoute values remain supported. For environment-only setup, choose `LLM_PROVIDER` and optionally `JARVIS_VISION_PROVIDER` from `omniroute`, `openai`, `gemini`, `openrouter` or `custom`. Set the corresponding uppercase prefix with `_API_KEY`, `_MODEL`, `_FALLBACK_MODEL`, `_VISION_MODEL` and if needed `_BASE_URL`. Environment keys remain plaintext wherever you defined them. Restart after editing the environment. Close an old CMD window to clear temporary overrides.

## Windows verification

Save a test profile, reopen the HUD and verify that the key field is blank and the test still works. Restore defaults and confirm that the original chat profile continues to work. Verify a rejected screen request makes no upstream call. Check the [Windows voice and vision walkthrough](phase-9-windows.md) before recording live approval.
