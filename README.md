# J.A.R.V.I.S — Just A Rather Very Intelligent System

> **Next-generation Windows desktop AI assistant • Python • Eel • Computer Vision • Voice • LLMs • Desktop Automation • Context**

J.A.R.V.I.S is a Windows-focused personal desktop AI assistant that combines **biometric authentication, speech recognition, local neural TTS, conversational AI, contextual interpretation, structured desktop automation, Android/ADB control, persistent conversation history, and a cinematic HUD interface**.

The project is deliberately engineered as more than a chatbot: the architecture separates **speech, interpretation, conversation, automation, security, execution, and presentation** so individual capabilities can be tested and evolved independently.

> **Stable/default branch:** `master`  
> **Active development branch:** `test-jarvis`  
> **Desktop release candidate · 1 January 2027**
>
> [**Desktop visual briefings**](docs/desktop-briefings.md) are available under **Briefings → Open briefing settings → Online briefings**. Enable speech, select the purple waveform and ask “What do we know about Bruce Wayne?” for a narrated visual answer. Use “That’ll be all” to close it and pause continuous listening.
>
> [Windows x64 setup and recovery](docs/desktop-release.md) covers the 1.0.0-rc1 installer and updates to an existing checkout. Live validation and final release approval remain open.
>
> [AI connections](docs/desktop-connections.md) supports separate Chat and Vision providers. With your gateway running, use `python run.py --find-vision` to try up to four listed free image models with generated digits. Choose the successful ID under **Settings → AI connections → Vision**, test it and save. This diagnostic never captures your screen.
>
> [Phase 11 interface](docs/phase-11-ui.md) · [Phase 9 progress](#phase-9-progress) · [Full roadmap](JARVIS_ROADMAP.md) · [Windows checks](docs/phase-9-windows.md) · [Test results](#test-results)

---

# 🚀 What J.A.R.V.I.S Can Do

## 🔐 1. Secure Authentication

J.A.R.V.I.S supports layered local authentication:

- Face authentication using **MTCNN-assisted face detection + FaceNet/InceptionResnetV1 embeddings**.
- Configurable similarity threshold.
- Consecutive-frame verification.
- Configurable authentication timeout.
- Voice phrase fallback.
- High-risk automation uses a deterministic security gate.
- Protected actions require:
  1. Explicit voice confirmation.
  2. Successful face authentication.
- Authorization fails closed rather than allowing an uncertain action.
- Authentication data can remain local and is excluded from version control.

The LLM/context layer does **not** bypass the deterministic security boundary.

---

# 🎙️ 2. Speech Recognition

J.A.R.V.I.S can use local speech recognition through **Faster-Whisper**.

Capabilities include:

- Local transcription.
- Automatic language detection.
- English and Hindi handling.
- CPU/GPU-aware model initialization.
- Configurable Whisper model.
- Configurable beam size.
- Configurable language-detection segments.
- English transcript recovery when Whisper produces an unreliable language classification.
- Optional Google Speech Recognition fallback.

Typical pipeline:

~~~text
Microphone
    ↓
Speech Recognition
    ↓
Transcript + detected language
    ↓
Contextual interpretation
    ↓
Command / Conversation
~~~

---

# 🧠 3. Chat and vision providers

Sign in and open **Settings → AI connections** to choose independent Chat and Vision models. Existing OmniRoute setups remain the default. Direct OpenAI, Gemini, OpenRouter and custom OpenAI-compatible services use the same non-streaming chat interface. Windows protects new keys entered through Settings with DPAPI. The app never returns a saved key to the editor.

- **Load models** lists exact IDs for the selected endpoint. **Test connection** checks text. **Test vision** verifies a generated image without accessing the desktop or webcam. Choose **Save connection** to apply changes.
- Chat uses bounded retries and an optional same-provider fallback for transient failures. Pending dialogue can be retried explicitly.
- JARVIS sends approved images once, without automatic retries or switching providers. Each visual question requires approval.
- See [provider setup and HTTP error recovery](docs/desktop-connections.md) for details.

---

# 🧩 4. Context-Aware Interpretation

A major Phase 8 capability is the **contextual interpretation layer**.

Instead of assuming speech-to-text output is perfect, J.A.R.V.I.S can treat it as an imperfect signal and use:

- Current raw transcript and detected language.
- Recent conversation history and rolling summary.
- Query-relevant SQLite long-term memory.
- Query-relevant structured user profile/preferences.
- Bounded cross-turn references to files, applications, people, tasks, and recent answers.
- Verified recent desktop application activity.
- Active selection, clarification, confirmation, and retry state.

to infer the user's intended meaning.

Examples:

~~~text
User: "open my resumy"

Context:
"We were discussing my resume."

JARVIS interpretation:
"open my resume"
~~~

It can also resolve contextual references such as:

- "it"
- "that"
- "this"
- "there"
- "the previous one"
- "the first one"
- incomplete follow-up commands

The interpretation layer returns structured information including:

~~~text
raw_transcript
interpreted_query
intent
confidence
needs_clarification
clarification_question
used_context
~~~

The runtime uses a selective policy instead of sending every request to a second LLM call. In `auto` mode, microphone speech is interpreted by default so standalone speech-recognition errors can be corrected; clear known application launches such as `open Chrome` use a deterministic fast path when no context needs resolution. Typed text is interpreted when conversation history, relevant stored memory, pending interaction/clarification, follow-up wording, or a target-sensitive action suggests it can help.

Configuration:

~~~env
JARVIS_INTERPRETATION_MODE=auto
JARVIS_INTERPRETATION_MIN_CONFIDENCE=0.70
~~~

Set the mode to `always` to interpret every non-empty utterance, or `off` to disable the interpreter. Explicit clarification requests are preserved even below the rewrite-confidence threshold. Pending clarification state remains active if the answer is still too uncertain.

For persisted chat turns, the effective `user_text` remains backward-compatible, while `raw_user_text`, `interpreted_user_text`, and interpretation metadata are saved separately when MongoDB persistence is available.

### Safety boundary

Contextual interpretation **does not execute actions**.

It only produces meaning for the downstream command/conversation system. Existing deterministic routing and authorization remain responsible for execution.

---

# 💬 5. Conversation Context

J.A.R.V.I.S maintains a conversation manager that provides:

- Conversation IDs.
- Recent-turn in-memory context.
- Configurable context window.
- New-conversation support.
- Loading of saved conversations.
- Optional MongoDB persistence.
- Separate UTC timestamps for user and assistant messages, displayed in the local timezone in chat history.
- Compact LLM-ready conversation context.

### Reopen a saved chat

Ask “Do we have context from our previous conversations?” or “What did we discuss last time?” after signing in. JARVIS asks which conversation you mean and shows up to five recent titles with timestamps. You can click a row, reply “the second one”, or say “the one about Notepad”. The title search checks the 20 most recent other conversations. If several titles match, choose a number from the shorter list.

The spoken prompt leaves the titles on screen. Only the chosen conversation is loaded for follow-up questions. Say “cancel” to keep the current chat. Numbered choices expire after three minutes. History requires MongoDB. If saved chats are unavailable, the current chat remains open.

Configuration:

~~~env
MONGODB_URI=mongodb://127.0.0.1:27017/jarvis
JARVIS_CHAT_COLLECTION=chats
JARVIS_CONTEXT_TURNS=8
~~~

Conversation persistence is separate from the dedicated long-term memory subsystem below.

### Phase 8.2 — Persistent Long-Term Memory

J.A.R.V.I.S now has a dedicated memory layer in `engine/memory.py`, separate from the recent-turn conversation manager and temporary interaction state.

- **Semantic memory:** stores high-confidence, durable, non-sensitive user-stated facts, preferences, and project context.
- **Episodic memory:** records successful structured automation actions with their user request and outcome.
- **Local persistence:** uses SQLite from Python's standard library; it does not require MongoDB or a vector database.
- **Memory updates:** a new semantic value with the same key supersedes the active prior value while retaining inactive history.
- **Relevance retrieval:** ranks memories by lexical overlap, importance, and memory type. Only query-relevant entries are added to the LLM/context-interpreter prompt.
- **Expiration:** episodic memories expire after a configurable period (90 days by default); explicit TTLs are supported for other temporary entries.
- **Selective extraction:** an LLM extraction prompt is attempted only for user utterances that look like durable first-person statements. Confidence thresholds, length checks, and sensitive-term filtering gate storage.
- **Memory management API:** the module exposes helpers to list, forget, clear, retrieve, and format memory for context. A dedicated HUD management panel is not yet implemented.

Configuration:

~~~env
JARVIS_MEMORY_ENABLED=1
JARVIS_MEMORY_DB_PATH=data/jarvis_memory.db
JARVIS_MEMORY_AUTO_EXTRACT=1
JARVIS_MEMORY_MIN_CONFIDENCE=0.72
JARVIS_MEMORY_CONTEXT_ITEMS=5
JARVIS_EPISODIC_MEMORY_TTL_DAYS=90
~~~

The local database is covered by the repository's database ignore rules. Back up or delete it separately from MongoDB chat history. Disabling memory with `JARVIS_MEMORY_ENABLED=0` prevents memory reads and writes. Automatic extraction can be disabled independently with `JARVIS_MEMORY_AUTO_EXTRACT=0`.

Memory inspection and cleanup are available to Python callers:

~~~python
from engine.memory import list_memories, forget_memory, clear_memories

memories = list_memories()
forget_memory(key="user.preferred_voice")  # Permanently forget all versions of this fact.
clear_memories(memory_type="episodic")     # Permanently delete all episodic memories.
~~~

There is not yet a HUD control for memory review/cleanup. Use these helpers deliberately: `clear_memories()` without a type deletes all memory records.

The memory store uses lexical retrieval. Embedding-based search and a dedicated memory management UI remain future work. See the [roadmap](JARVIS_ROADMAP.md) for the outstanding live checks.

### Phase 8.3 — Structured User Profile / Preferences / Working Context

The new `engine/user_context.py` module provides a structured profile layer over the existing SQLite memory store.

- Stores profile facts under stable, category-tagged keys: `profile.preference.*`, `profile.communication.*`, `profile.project.*`, and `profile.general.*`.
- Exposes `save_profile_item()`, `get_profile_items()`, and `build_user_profile_context()` for durable profile creation, inspection, and query-relevant retrieval.
- Recognizes compatible existing semantic keys such as `user.preferred_voice`, `user.response_style`, and `project.jarvis.stack` as profile context without migrating or duplicating them.
- Sends only lexically relevant profile items to the contextual interpreter and response prompt. Profile text is labelled as reference data, not instructions; unrelated profile entries should not be injected.
- Keeps temporary selections/clarifications in `engine/interaction_state.py`, separate from durable SQLite profile facts.
- The new `JARVIS_PROFILE_CONTEXT_ITEMS=5` setting caps profile items included per query.
- Regression tests cover profile persistence/categorization, relevance filtering, sensitive/low-confidence rejection, legacy-key compatibility, and interpreter wiring.

**Validation status:** the project owner reports the profile-specific tests, updated full suite, and live preference-retrieval check passing locally on 2026-10-09.


### Phase 8.4 — Conversation Summarization & Context Compression

J.A.R.V.I.S now has a rolling summary layer in `engine/conversation_summary.py`, integrated with `ConversationManager`.

- After the conversation exceeds the configured summary trigger, earlier turns are summarized and the configured recent-turn window is retained verbatim.
- The rolling summary is updated with new older turns, and `build_context()` supplies both the summary and recent turns to the contextual interpreter and response prompt.
- The summary prompt is instructed to preserve goals, key facts, decisions, filenames/paths, constraints, unresolved questions and pending tasks without inventing outcomes or following instructions embedded in the transcript.
- If OmniRoute fails, returns an empty response, or returns an overlong summary, JARVIS falls back to a bounded extractive recap instead of dropping the older turns without a summary.
- Starting a new conversation clears its in-memory summary. Saved conversation loading rebuilds a summary from older loaded turns when the trigger is exceeded.
- Summary is session-memory state, not a new database: when MongoDB history is available, loading a saved conversation can reconstruct it; with no persistence, it does not survive application restart.
- Seven regression tests cover trigger behavior, rolling updates, conversation reset, disabled mode, summary prompt content, and LLM-failure/empty-response fallback.

Configuration:

~~~env
JARVIS_CONVERSATION_SUMMARY_ENABLED=1
JARVIS_SUMMARY_TRIGGER_TURNS=12
JARVIS_CONVERSATION_SUMMARY_MAX_CHARS=1800
JARVIS_SUMMARY_INPUT_MAX_CHARS=12000
~~~

**Validation status — complete (2026-10-11):** the owner confirmed live recall of `rolling-summary-checkpoint` and its purpose after multiple unrelated exchanges. The later timestamp-specific tests passed 2/2 and the full regression suite passed 75/75 with six dependency warnings. Chat transcripts now show each user/assistant timestamp to the second in local time, with UTC available on hover; saved chats preserve per-message timestamps.

### Phase 8.5 — Contextual Follow-Ups & Reference Resolution

The first Phase 8.5 changes connect the existing pending-selection state to contextual interpretation and tolerate speech-recognition punctuation loss during file search:

- Clear ordinal choices such as “the second one” and wrapped numeric choices such as “option 3” are resolved deterministically before an LLM can paraphrase them.
- Descriptive answers such as “the one in Downloads” still go through contextual interpretation with the active candidate list supplied.
- File-name matching retains literal exact-match priority, then compares a punctuation/spacing-insensitive form so transcripts like `jarvis phase85 selection check 20261011 txt` can match `jarvis-phase85-selection-check-20261011.txt`.
- Duplicate normalized filename matches remain a candidate list rather than being silently guessed.
- Cancellation (“no”) and the explicit “all” choice are kept intact.
- Regression coverage lives in `tests/test_contextual_followups.py` and `tests/test_speech_filename_matching.py`.

**Status:** Initial selection-resolution work is committed; focused tests and the full suite must be run locally. Resolving arbitrary past file/application/task references and more general multi-turn continuation remain open. Ambiguous “yes” / “do it” responses must never bypass explicit confirmation or automation security gates.

---

# 🖥️ 6. Structured Desktop Automation

J.A.R.V.I.S has a structured automation layer based around actions, routing, execution and authorization.

The automation system can handle:

### Applications

Natural-language application commands can launch configured Windows applications, including:

- Chrome
- Edge
- VS Code
- Spotify
- Notepad
- Calculator
- Paint
- File Explorer
- Task Manager
- Command Prompt
- Windows Terminal

Example:

~~~text
"Open VS Code."
"Launch Spotify."
"Start File Explorer."
~~~

### Application window reading and state

On Windows, the application automation layer can:

- Detect visible windows for supported allowlisted applications.
- Read text exposed by supported Windows UI Automation controls (for example, Notepad edit/document controls) through `pywinauto`.
- Answer questions using extracted visible text, with deterministic extraction for supported named fields and a source-grounded LLM path for other questions.
- Distinguish recent JARVIS application actions from a live window-state check.
- Request a graceful close through `WM_CLOSE`, preserving the application's own unsaved-changes prompt rather than force-terminating its process.
- Keep extracted document contents transient for the immediate response rather than automatically saving them as long-term memory.

Reading depends on the application exposing accessible controls. This is not a universal screenshot/OCR engine and does not guarantee that every application exposes its full document contents.

---

# 📁 7. Filesystem Automation

The structured filesystem layer supports:

### Files

- Find
- Open
- Create
- Rename
- Move
- Copy
- Delete

### Folders

- Open
- List
- Create
- Rename
- Move
- Delete

### Intelligent matching

File resolution uses ranked matching such as:

1. Exact filename
2. Exact filename stem
3. Substring/stem match

Matching is case-insensitive and can suppress weaker matches when a stronger match is available.

### Multiple-result selection

J.A.R.V.I.S can present multiple matches and understand selections such as:

~~~text
"the first one"
"number two"
"option one"
"second"
"the third file"
~~~

This selection state is designed to connect with the contextual interpretation layer.

---

# 🛡️ 8. Security-Aware Automation

Automation is intentionally separated from conversational generation.

High-risk operations are classified and routed through the authorization layer.

Examples include:

- File/folder deletion.
- Shell/PowerShell execution.
- Process termination.
- System power operations.
- System-setting changes.
- Software installation/uninstallation.

The architecture follows:

~~~text
Natural language
      ↓
Context / Intent
      ↓
AutomationAction
      ↓
Risk classification
      ↓
Authorization gate
      ↓
Executor
~~~

The LLM cannot directly bypass the authorization layer.

For screen, camera and other voice-only permissions, try “confirmed”, “approved”, “yes”, “go ahead” or “हाँ”. JARVIS checks the whole reply locally and asks once more if the words are unclear. Say “no” or “cancel” to stop immediately. Silence also cancels. Critical operations such as deleting files still require explicit approval (“I confirm” or “approved”) and face authentication. Approval applies only to the requested operation.

For protected actions:

~~~text
Protected request
      ↓
Explicit confirmation
      ↓
Face authentication
      ↓
Execution
~~~

---

# 📱 9. Android / ADB Automation

J.A.R.V.I.S can interact with Android devices through **ADB**.

Supported integrations include:

- Phone calls.
- SMS.
- Device preparation through `device.bat`.
- USB ADB.
- Wireless ADB when the device is configured for it.

This allows desktop voice commands to trigger actions on a connected Android device.

---

# 📲 10. External Application Automation

Existing integrations include:

- YouTube playback.
- WhatsApp messaging.
- WhatsApp calls.
- WhatsApp video calls.
- Browser/application launching.
- Windows application aliases.
- Android/ADB operations.

These are routed through the structured automation system where applicable.

---

# 🔊 11. Local Neural TTS

J.A.R.V.I.S uses **Kokoro-82M** as the primary local neural TTS engine.

Advantages:

- Runs locally after model assets are available.
- No recurring TTS API quota.
- Configurable English voice.
- Configurable Hindi voice.
- Configurable speech speed.
- Sentence-level pause support.
- Interruptible playback infrastructure.
- SAPI5 fallback if Kokoro is unavailable.

Example configuration:

~~~env
JARVIS_TTS_ENABLED=1
JARVIS_TTS_ENGINE=kokoro
JARVIS_TTS_LANGUAGE=auto
JARVIS_TTS_EN_VOICE=bm_george
JARVIS_TTS_HI_VOICE=hm_omega
JARVIS_KOKORO_SPEED=0.92
JARVIS_TTS_SENTENCE_PAUSES=1
~~~

### Voice audition status

A standalone voice-audition helper has been planned, but `tests/voice_audition.py` is **not present in the inspected `test-jarvis` branch snapshot**. The earlier documented command must not be treated as available until the script is added and committed.

---

# 🎭 12. JARVIS Personality

The response layer includes a dedicated JARVIS persona prompt.

The intended delivery is:

- Calm.
- Confident.
- Precise.
- Understated.
- Technically competent.
- Concise by default.
- Professional rather than generic-chatbot-like.
- Occasional subtle dry wit.
- Context-aware.
- Natural use of "Sir" rather than forced repetition.

The persona explicitly avoids generic filler such as:

~~~text
"Sure!"
"Absolutely!"
"I'd be happy to help!"
"Great question!"
"No worries!"
~~~

Failures are intended to communicate:

1. What failed.
2. Why it failed when known.
3. What useful next action is available.

This separates **JARVIS behavior/personality** from the underlying model provider.

---

# 🎨 13. Cinematic HUD

![JARVIS desktop home with the animated orb, command shortcuts and voice controls](docs/phase-11-hud.jpg)

The desktop interface runs locally through Eel. The preview uses simulated events in Chromium.

- Sign in with the existing authentication flow and follow the camera and voice feedback.
- Type a request, press **Alt+J** to speak once or use the purple waveform for continuous listening.
- Select a sample request to fill the message box. Review it and press **Enter** to send.
- Read and copy answers after speech finishes. Long reports and code blocks scroll within the response.
- Search recent conversation titles, switch chats and continue a saved conversation. Use **Esc** to return.
- Adjust speech and visual permissions in Settings. The interface reports save failures and offers a reload.

The orb pauses when hidden or covered by a panel and respects reduced motion. The interface loads its scripts locally. See the [Phase 11 controls and Windows walkthrough](docs/phase-11-ui.md).

---

# 🏗️ Architecture

~~~text
                    ┌──────────────────────┐
                    │   Porcupine Hotword  │
                    │       Process        │
                    └──────────┬───────────┘
                               │
                               ▼
                     JARVIS Main Process
                               │
          ┌────────────────────┼────────────────────┐
          ▼                    ▼                    ▼
      Eel HUD              Speech/STT         Authentication
          │                    │                    │
          │              Faster-Whisper             ├── Face
          │                    │                    └── Voice
          │                    ▼
          │            Context Interpreter
          │                    │
          │              ┌─────┴─────┐
          │              ▼           ▼
          │        Conversation   Automation
          │              │           │
          │              │      AutomationAction
          │              │           │
          │              │      Security Gate
          │              │           │
          │              │        Executor
          │              │           │
          │              │     ┌─────┼──────┐
          │              │     ▼     ▼      ▼
          │              │   Files  Apps   ADB
          │              │
          │              ▼
          │          OmniRoute LLM
          │
          ▼
       JARVIS HUD
          │
          ▼
      Kokoro TTS
          │
          ▼
       Audio Output
~~~

---

# 📂 Project Structure

```text
J.A.R.V.I.S/
│
├── engine/
│   ├── auth/
│   │   ├── recognizer.py
│   │   ├── voice_auth.py
│   │   ├── capture_samples.py
│   │   └── trainer.py
│   │
│   ├── automation/
│   │   ├── actions.py
│   │   ├── application_state.py
│   │   ├── applications.py
│   │   ├── dialogue.py
│   │   ├── executor.py
│   │   ├── filesystem.py
│   │   ├── router.py
│   │   ├── security.py
│   │   └── windows_apps.py
│   │
│   ├── command.py
│   ├── context_interpreter.py
│   ├── conversation.py
│   ├── conversation_summary.py
│   ├── duplex.py
│   ├── intelligence_context.py
│   ├── intent_classifier.py
│   ├── interaction_state.py
│   ├── interaction_trace.py
│   ├── legacy_routing.py
│   ├── llm_client.py
│   ├── llm_recovery.py
│   ├── memory.py
│   ├── mongo_store.py
│   ├── persona.py
│   ├── reference_resolver.py
│   ├── settings_store.py
│   ├── stt.py
│   ├── system_resources.py
│   ├── tts.py
│   ├── user_context.py
│   ├── vision.py
│   └── wake_word.py
│
├── tests/
│   ├── test_application_automation.py
│   ├── test_chat_timestamps.py
│   ├── test_command_recovery.py
│   ├── test_context_interpreter.py
│   ├── test_contextual_followups.py
│   ├── test_continuous_listening.py
│   ├── test_continuous_listening_ui.py
│   ├── test_conversation_summarization.py
│   ├── test_conversation_ui_regression.py
│   ├── test_intelligence_context.py
│   ├── test_intent_classifier.py
│   ├── test_interaction_trace.py
│   ├── test_legacy_routing.py
│   ├── test_llm_client.py
│   ├── test_llm_recovery.py
│   ├── test_memory.py
│   ├── test_open_file_routing.py
│   ├── test_permission_architecture.py
│   ├── test_persona_tts.py
│   ├── test_phase8_e2e.py
│   ├── test_phase9_handoff.py
│   ├── test_phase9_vision.py
│   ├── test_phase9_voice_interruption.py
│   ├── test_reference_resolver.py
│   ├── test_speech_filename_matching.py
│   ├── test_system_resource_routing.py
│   ├── test_system_resource_ui_contract.py
│   ├── test_system_resources.py
│   └── test_user_context.py
│
├── www/
│   ├── index.html
│   ├── controller.js
│   ├── main.js
│   └── style.css
│
├── main.py
├── run.py
├── device.bat
├── requirements.txt
├── .env.example
└── JARVIS_ROADMAP.md
```
---

# ⚙️ Installation

## Requirements

- Windows 10/11
- Python 3.11 recommended
- Git
- Webcam
- Microphone
- Internet access for OmniRoute-backed LLM requests and optional Google STT fallback
- ADB for Android automation
- MongoDB optional for persistent conversation history
- CUDA-capable GPU optional for accelerated ML workloads

## Clone

~~~bash
git clone --branch test-jarvis https://github.com/AbhiDevLab/J.A.R.V.I.S.git
cd J.A.R.V.I.S
~~~

## Virtual environment

~~~bash
python -m venv envjarvis
.\\envjarvis\\Scripts\\activate
~~~

## Dependencies

Install the packages listed in `requirements.txt`.

For the installer’s exact versions on a fresh Windows x64 Python 3.11 environment, use `python -m pip install -r requirements-windows.lock`. For an existing working environment, keep the current environment and run `python -m pip check` after updates. The keyless wake-word dependency Porcupine 1.9.5 remains pinned for compatibility, although upstream support has ended.

The current environment includes dependencies for:

- Eel
- Faster-Whisper
- SpeechRecognition / PyAudio
- Kokoro
- soundfile
- espeak-ng loader
- pyttsx3
- pygame
- PyTorch / TorchVision
- FaceNet / facenet-pytorch
- OpenCV
- Pillow / NumPy
- pyautogui
- pywhatkit
- Porcupine
- requests
- optional pymongo

---

# 🔧 Environment Configuration

Keep an existing `.env`. New installations can copy `.env.example` and configure providers in Settings after sign-in.

## OmniRoute

~~~env
LLM_PROVIDER=omniroute
OMNIROUTE_BASE_URL=http://localhost:20128/v1
OMNIROUTE_API_KEY=your_omniroute_api_key
OMNIROUTE_MODEL=your_model_or_team
OMNIROUTE_TIMEOUT=180
~~~

J.A.R.V.I.S communicates with OmniRoute locally. The configured OmniRoute model can be a single model or a routing/team configuration.

## Authentication

~~~env
JARVIS_AUTH_ID=1
JARVIS_AUTH_FRAMES=3
JARVIS_AUTH_TIMEOUT=20
JARVIS_AUTH_THRESHOLD=0.8
JARVIS_AUTH_OVERLAY_SECONDS=4
~~~

## Voice authentication

New installations leave voice fallback off. If you opt in, choose a private phrase and set the flag to 1. The fallback sends audio to a remote recognizer. Keep the phrase out of Git.

~~~env
JARVIS_VOICE_ENABLED=0
JARVIS_VOICE_PHRASE=
JARVIS_VOICE_TIMEOUT=20
~~~

## Speech recognition

~~~env
JARVIS_STT_ENABLED=1
JARVIS_STT_MODEL=small
JARVIS_STT_DEVICE=auto
JARVIS_STT_COMPUTE_TYPE=auto
JARVIS_STT_BEAM_SIZE=5
JARVIS_STT_LANGUAGE_DETECTION_SEGMENTS=2
JARVIS_STT_FALLBACK_GOOGLE=1
~~~

## TTS

~~~env
JARVIS_TTS_ENABLED=1
JARVIS_TTS_ENGINE=kokoro
JARVIS_TTS_LANGUAGE=auto
JARVIS_TTS_EN_VOICE=bm_george
JARVIS_TTS_HI_VOICE=hm_omega
JARVIS_KOKORO_SPEED=0.92
JARVIS_TTS_SENTENCE_PAUSES=1
~~~

## Conversation

~~~env
MONGODB_URI=mongodb://127.0.0.1:27017/jarvis
JARVIS_CHAT_COLLECTION=chats
JARVIS_CONTEXT_TURNS=8
~~~

> Never commit real API keys, `.env`, biometric samples, embeddings, private databases, or test audio.

---

# ▶️ Running J.A.R.V.I.S

Full mode:

~~~bash
python run.py
~~~

GUI/main process:

~~~bash
python main.py
~~~

When `run.py` is used, the application manages the main JARVIS process and hotword listener.

---

# 🧪 Testing

### Test results

[Regression run #140](https://github.com/AbhiDevLab/J.A.R.V.I.S/actions/runs/53153768094) passed **591 tests** with 5 warnings and repeated 20 mocked voice tests on Windows. The [Windows package job](https://github.com/AbhiDevLab/J.A.R.V.I.S/actions/runs/53153768231) installed 1.0.0-rc1 on Windows x64 with Python 3.11, passed dependency and app import checks, and reopened a Windows-protected dummy credential in a new process. To repeat this check in a temporary directory on Windows, run `python tools/check_windows_release.py` from a clean checkout. It downloads the locked dependencies.

The local suite passed 591 tests with 6 warnings. Packaging checks included archive verification, rollback, user data preservation and recovery. A local HTTP fixture reproduced vision errors 404 and 503 and read generated JPEG cards using OCR. The [briefing walkthrough](tests/ui/desktop_briefing_smoke.py) passed over a loopback Eel connection with simulated audio and source responses. The separate [Chromium checks](tests/ui/phase11_smoke.py) passed with simulated desktop events across five window sizes. The [Windows walkthrough](docs/phase-11-ui.md#deferred-windows-walkthrough) remains open.

Run `python -m pytest -q` from the repository root. The earlier Phase 9 results below refer to [`9d9e001`](https://github.com/AbhiDevLab/J.A.R.V.I.S/commit/9d9e0019cd3e3a45ef34d687154789fcde7f7875) on `test-jarvis`.

| Environment | Result | Scope |
| --- | --- | --- |
| Owner's Windows installation | **411 passed**, 6 warnings in 229.31 seconds | Full local pytest run reported by the owner |
| [GitHub Actions #130](https://github.com/AbhiDevLab/J.A.R.V.I.S/actions/runs/52306351575) | **389 passed**, 5 warnings | Regression suite in the GitHub checkout |
| Windows voice job in the same run | **20 passed** | A subset of the regression tests using simulated devices |

Test discovery can differ between a local checkout and CI. Live microphone, speaker, camera and vision-model checks are tracked in the [Phase 9 Windows checklist](docs/phase-9-windows.md).

The [tracked tests](tests/) include [voice interruption](tests/test_phase9_voice_interruption.py), [microphone handoff](tests/test_phase9_handoff.py) and [visual permissions and requests](tests/test_phase9_vision.py).

The conversation viewer provides a **History** button while viewing a saved chat. Closing the viewer with Escape restores the main HUD and hides the SiriWave screen. User and assistant messages display separate timestamps in local date/time, with UTC timestamps available on hover; saved chats retain separate timestamps in MongoDB while older records fall back to their existing turn timestamp. The owner confirmed chat switching, Escape recovery, and live long-conversation continuity. Phase 8.4 is closed. The Phase 8.9 command pipeline has automated end-to-end coverage. Broader live Phase 8 validation remains open.

~~~bash
python -m pytest -v tests/test_conversation_ui_regression.py
python -m pytest -v
~~~

The regression suite covers contextual interpretation, memory/profile retrieval, conversation summarization, cross-turn references, structured intent classification, desktop/application routing, authorization, LLM retry/fallback, TTS recovery, and shared per-turn intelligence-context assembly. Automated tests do not replace the remaining live Windows microphone, TTS-device, face-authentication/security, and end-to-end desktop checks.

---

# 🧪 Development Workflow

The architecture is designed so individual layers can be tested independently.

~~~text
Unit / Regression Tests
        ↓
Component Tests
        ↓
Voice / STT Audition
        ↓
Live JARVIS Test
        ↓
End-to-End Automation Validation
~~~

This avoids using the entire application as the only test harness.

---

# 🗺️ Current Development Roadmap

The [full development checklist](JARVIS_ROADMAP.md) tracks implementation, automated tests and live verification separately.

| Phase | Focus | Status on `test-jarvis` |
| --- | --- | --- |
| 6 | Conversational system | ✅ Complete |
| 7 | Desktop automation | ✅ Secure automation, application control and filesystem automation complete |
| 8 | Intelligence and context | 🟡 Live validation and the final checkpoint remain open |
| 9 | Advanced voice and vision | 🟡 Implemented and regression-tested. Live hardware and vision-model checks remain open |
| 10 | AI provider and model configuration | 🟡 [Implemented and tested](docs/desktop-connections.md). Verify live Windows profiles |
| 11 | UI and experience polish | 🟡 [Implementation complete](docs/phase-11-ui.md). Live Windows walkthrough deferred |
| 12 | Production and release | 🟡 [Windows installer and release candidate built](docs/desktop-release.md). Live acceptance pending |

### Phase 9 progress

| Milestone | Available now | Remaining Windows check |
| --- | --- | --- |
| 9.1 Continuous listening | Authenticated hands-free mode with pause and restart | Core listening verified. Check both waveform buttons |
| 9.2 Speech interruption | Follow-up replies without another wake word, wake-word interruption and optional echo cancellation | Check timing, speech preservation and false interruptions on your devices |
| 9.3 Wake-word reliability | JARVIS filters duplicate wake words and retries after device errors | Reconnect the microphone and verify one activation per request |
| 9.4 Voice preferences | English and Hindi Kokoro voices and speed in Settings | Listen in both languages and verify preferences after restart |
| 9.5 Screen understanding | Ask a question about the primary screen | Verify an answer and a cancelled request |
| 9.6 Camera interaction | Ask a question about one webcam image | Check camera selection, image quality and release |
| 9.7 Multimodal commands | Compare screen and camera images in one request | Validate a comparison with a model that supports two images |

**Speech interruption** defaults to saying “Jarvis” during playback. Keep wake-word-free interruption disabled until the [echo cancellation checks](docs/phase-9.2-voice-interaction.md) pass on the target devices.

**Visual questions** require an image-capable model in **AI connections → Vision** or the matching environment settings. Screen and camera access start disabled. Enable each source separately in **Settings → Visual questions**. After a fresh spoken confirmation, JARVIS sends one image per requested source through the selected provider. The images may leave your computer.

Use `python run.py --find-vision` to try up to four advertised free image models without changing settings. Use `python run.py --test-vision` to check image input without sharing your desktop. JARVIS sends a generated test card once and checks the digits in the reply. A live screen question captures only what is visible on the primary display at approval time.

See the [Windows setup and validation guide](docs/phase-9-windows.md) for troubleshooting and the remaining checks.

### Phase 8 objective

> Give JARVIS the ability to infer what the user means from imperfect speech, conversation history, memory, and current interaction state.

Phases 8.1–8.4 and 8.8 are complete. Live checks remain open for contextual follow-ups, intent routing, error recovery, the integrated command pipeline and local interaction tracing, including its opt-out setting.

### Remaining Phase 8 work

- Complete cross-turn continuity tests for files, applications, tasks, and previous answers, including genuinely ambiguous references.
- Validate long-term memory and profile/preferences retrieval across fresh sessions and long conversations.
- Complete live Windows voice/STT, TTS-device failure, face-authentication/authorization denial, and guarded desktop-action checks.
- Verify explicit retry/cancel/new-request behavior under live OmniRoute failure and recovery.
- Reconcile legacy application, YouTube, and messaging routes with the structured action-history path where required; do not bypass existing security gates.
- Finish Phase 8.9 end-to-end validation, then record and commit the final Phase 8 checkpoint.

See [JARVIS_ROADMAP.md](JARVIS_ROADMAP.md) for the detailed validation checklist, including Phase 8.10 interaction tracing.

---

# 💼 Portfolio / Project Showcase Reference

The following describes the project accurately without reducing it to a simple chatbot:

### Project type

**AI-powered desktop voice assistant / intelligent automation agent**

### Core technologies

**Python, Eel, PyTorch, FaceNet, MTCNN, Faster-Whisper, Kokoro TTS, OmniRoute, MongoDB, SQLite, OpenCV, PyAutoGUI, ADB, Porcupine, HTML/CSS/JavaScript**

### Strong technical points

- Designed a modular desktop AI assistant architecture in Python.
- Integrated computer vision-based face authentication using FaceNet embeddings.
- Implemented local speech recognition using Faster-Whisper with fallback handling.
- Integrated local neural TTS using Kokoro-82M with configurable voices and SAPI5 fallback.
- Built an OpenAI-compatible OmniRoute LLM client for provider/model abstraction.
- Implemented conversation IDs, recent context management and optional MongoDB persistence.
- Built a contextual interpretation layer that corrects obvious STT errors and resolves conversational references.
- Developed structured desktop automation for applications and filesystem operations.
- Implemented ranked file matching and natural-language multi-result selection.
- Added deterministic authorization gates for high-risk actions.
- Integrated Android automation through ADB.
- Built a cinematic Eel-based HUD for voice interaction and conversational feedback.
- Added regression tests for contextual interpretation, persistent memory lifecycle/retrieval, secure authorization, filesystem routing, persona/TTS behavior, and structured profile context.

### Portfolio-friendly one-line description

> **J.A.R.V.I.S is a modular Python-based desktop AI assistant that combines multimodal authentication, local speech/TTS, OmniRoute-powered conversational intelligence, contextual interpretation, secure desktop automation, Android/ADB control, and a cinematic Eel HUD.**

### What makes the project technically interesting

The main engineering focus is not simply calling an LLM. J.A.R.V.I.S separates:

~~~text
Perception
→ Interpretation
→ Conversation / Intent
→ Deterministic Automation
→ Security
→ Execution
→ Voice / UI Feedback
~~~

This allows the system to use LLMs for **language understanding without allowing the model to directly bypass deterministic security and execution boundaries**.

---

# ⚠️ Current Limitations

- Windows-focused implementation.
- Some automation depends on installed applications and local paths.
- Android functionality requires ADB and a configured device.
- Google STT fallback requires internet access.
- A configured and reachable provider is required for conversational AI.
- Current LLM requests are non-streaming.
- Phase 8.2 memory is implemented using local SQLite with lexical relevance retrieval; embedding-based retrieval and a memory-management UI remain future work.
- Phase 8.3 introduces category-tagged user profile/preferences/project context stored in the existing SQLite memory layer. Only query-relevant profile records are injected; temporary clarification/selection state remains in `engine/interaction_state.py` and is not persisted as a profile fact.
- The conversation viewer now exposes a History control while a saved conversation is open. Closing it with Escape restores the main HUD and hides the SiriWave processing screen; run the UI regression tests after pulling this fix.
- Raw transcript and interpreted query are saved as separate fields on MongoDB conversational records when persistence is available; structured automation action history is not yet unified across every legacy route.
- Phase 7.3 live validation was reported as complete by the project owner; the roadmap records that report, but this audit session did not independently rerun local live checks.
- Kokoro's first initialization can take longer because the local pipeline/model is loaded and cached.
- Windows account storage and live provider checks are still required before release.

---

# 🔒 Security & Privacy

Keep these out of version control:

- `.env`
- API keys
- Face samples
- Face embeddings
- Runtime databases
- Private conversation data
- Test audio
- Virtual environments
- Logs/caches

J.A.R.V.I.S is currently designed as a **personal/local Windows desktop application**, not a multi-user server.

---

# 📌 Development Philosophy

The project follows several architectural principles:

1. **LLMs interpret; deterministic code executes.**
2. **Security-sensitive actions fail closed.**
3. **Speech recognition is treated as an imperfect input signal.**
4. **Conversation context is separate from long-term memory.**
5. **UI, voice, automation and intelligence are modular components.**
6. **Features are considered complete only after regression/live validation.**
7. **Local-first components are preferred where practical.**

---

# 📄 License

See the repository for the current license information.

---

**J.A.R.V.I.S — perception, reasoning, conversation and action in one personal desktop system.**
