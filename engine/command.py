import os
import re
import queue
import threading
import time
from datetime import datetime, timezone
import speech_recognition as sr
import eel

from engine import providers, connections, duplex, vision, briefings, briefing_session, chat_recall
from engine.wake_word import (
    should_pause_hotword as _should_pause_hotword,
    route_hotword_activation as _route_hotword_activation,
)
from engine.tts import speak as _tts_speak
from engine.stt import detect_text_language, transcribe_audio
from engine.llm_client import ask_llm, LLMRequestError
from engine.llm_recovery import resolve_pending_retry
from engine.conversation import get_conversation_manager
from engine.intent_classifier import classify_intent
from engine.context_interpreter import (
    interpret_query,
    should_interpret_query,
)
from engine.interaction_state import get_interaction_state
from engine.memory import (
    extract_memories_from_turn,
    record_episode,
)
from engine.legacy_routing import (
    is_legacy_message_command,
    is_legacy_open_command,
    is_legacy_youtube_command,
)
from engine.reference_resolver import (
    assistant_requests_confirmation,
    is_clear_affirmative_confirmation,
    is_clear_negative_confirmation,
    assistant_requests_user_reply,
)
from engine.persona import build_jarvis_prompt

from engine.settings_store import (
    load_settings,
    update_settings,
)

from engine.intelligence_context import build_turn_intelligence_context
from engine.interaction_trace import (
    new_interaction_trace_id,
    record_interaction_trace,
)

from engine.automation import (
    route_command,
    complete_action,
    execute_action,
)

conversation_manager = get_conversation_manager()
_presentation = briefing_session.Presentation()

# Continuous STT and Porcupine share the microphone by alternating ownership:
# STT marks mic_busy_event during capture; Porcupine is allowed to listen only
# during TTS playback, when STT has released the device.
_continuous_listening_event = threading.Event()
_hotword_paused_event = None
_continuous_thread = None
_continuous_thread_lock = threading.Lock()
_assistant_ready = False
_ready_event = None
_command_lock = threading.Lock()
_microphone_lock = threading.Lock()
_continuous_input_queue = queue.Queue()


def _is_stop_listening_request(text):
    value = " ".join(
        re.sub(r"[^a-z0-9 ]+", " ", str(text or "").casefold()).split()
    )
    return value in {
        "stop listening",
        "pause listening",
        "stop continuous listening",
        "pause continuous listening",
        "jarvis stop listening",
        "jarvis pause listening",
    }


def _bounded_env_float(name, default, minimum, maximum):
    """Read and clamp an audio-tuning value from the environment."""
    try:
        value = float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = float(default)
    return max(minimum, min(value, maximum))


def _environment_flag(name, default=True):
    value = os.getenv(name)
    if value is None:
        return bool(default)
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _configure_continuous_recognizer(recognizer):
    """Apply conservative adaptive-energy VAD and phrase-endpoint settings."""
    pause_threshold = _bounded_env_float(
        "JARVIS_CONTINUOUS_PAUSE_THRESHOLD", 0.8, 0.35, 2.0
    )
    recognizer.pause_threshold = pause_threshold
    recognizer.dynamic_energy_threshold = _environment_flag(
        "JARVIS_VAD_DYNAMIC_ENERGY", True
    )
    recognizer.dynamic_energy_adjustment_damping = _bounded_env_float(
        "JARVIS_VAD_ADJUSTMENT_DAMPING", 0.15, 0.01, 0.99
    )
    recognizer.dynamic_energy_ratio = _bounded_env_float(
        "JARVIS_VAD_ENERGY_RATIO", 1.5, 1.0, 3.0
    )
    recognizer.phrase_threshold = _bounded_env_float(
        "JARVIS_VAD_PHRASE_THRESHOLD", 0.3, 0.1, 1.5
    )
    recognizer.non_speaking_duration = min(
        _bounded_env_float(
            "JARVIS_VAD_NON_SPEAKING_DURATION", 0.5, 0.1, 1.5
        ),
        pause_threshold,
    )
    return _bounded_env_float(
        "JARVIS_CONTINUOUS_PHRASE_LIMIT", 8.0, 2.0, 20.0
    )


def _dispatch_wakes(wake_event):
    """Consume one wake in the authenticated assistant without injecting keystrokes."""
    while True:
        wake_event.wait()
        try:
            if _assistant_ready and not _continuous_listening_event.is_set():
                _safe_display("ShowSiriWave")
                allCommands()
        except Exception as exc:
            print(f"Wake request failed ({type(exc).__name__}).")
        finally:
            wake_event.clear()


def _continuous_listening_loop(stop_event):
    global _continuous_thread

    try:
        recognizer = sr.Recognizer()
        phrase_limit = _configure_continuous_recognizer(recognizer)

        # Do not open the input device until the separate Porcupine process has
        # acknowledged that it released its stream.
        if _hotword_paused_event is not None:
            for _ in range(50):
                if stop_event.is_set() or not _continuous_listening_event.is_set():
                    return
                if _hotword_paused_event.is_set():
                    break
                stop_event.wait(0.1)
            if not _hotword_paused_event.is_set():
                raise RuntimeError(
                    "Wake-word listener did not release the microphone."
                )

        calibrate = True
        _safe_display(
            "setContinuousListeningStatus",
            True,
            "Listening",
        )

        while (
            not stop_event.is_set()
            and _continuous_listening_event.is_set()
        ):
            try:
                query, language, is_voice_input = (
                    _continuous_input_queue.get_nowait()
                )
            except queue.Empty:
                query, language = takecommand(
                    return_language=True,
                    recognizer=recognizer,
                    listen_timeout=1.0,
                    phrase_time_limit=phrase_limit,
                    calibrate=calibrate,
                    raise_on_capture_error=True,
                )
                calibrate = False
                is_voice_input = True

            if stop_event.is_set() or not _continuous_listening_event.is_set():
                break

            if not query:
                continue

            if _is_stop_listening_request(query):
                update_settings({"continuous_listening": False})
                _continuous_listening_event.clear()
                stop_event.set()
                speak(
                    "Continuous listening is paused.",
                    language=language or "en",
                )
                break

            _safe_display(
                "setContinuousListeningStatus",
                True,
                "Processing your request",
            )
            allCommands(
                query,
                voice_input=is_voice_input,
                detected_language=language,
            )

            if (
                not stop_event.is_set()
                and _continuous_listening_event.is_set()
            ):
                _safe_display(
                    "setContinuousListeningStatus",
                    True,
                    "Listening",
                )

    except Exception as exc:
        print(
            "Continuous listening stopped after an error: "
            f"{type(exc).__name__}: {exc}"
        )
        update_settings({"continuous_listening": False})
        _safe_display(
            "setContinuousListeningStatus",
            False,
            "Microphone unavailable",
        )

    finally:
        with _continuous_thread_lock:
            if _continuous_thread is threading.current_thread():
                _continuous_thread = None
                _continuous_listening_event.clear()
        _safe_display(
            "setContinuousListeningStatus",
            False,
            "Paused",
        )


def is_assistant_ready():
    return _assistant_ready


def set_assistant_ready(ready=True):
    """Enable automatic listening only after the authentication flow succeeds."""
    global _assistant_ready
    _assistant_ready = bool(ready)
    if _ready_event is not None:
        if _assistant_ready:
            _ready_event.set()
        else:
            _ready_event.clear()

    if not _assistant_ready:
        _presentation.clear()
        if get_interaction_state().state_type == chat_recall.STATE:
            get_interaction_state().clear()
        setContinuousListening(False)
        return {"success": True, "enabled": False}

    if os.getenv("JARVIS_RECOVERY_MODE") != "1" and load_settings().get("continuous_listening", False):
        return setContinuousListening(True)

    return {"success": True, "enabled": False}


@eel.expose
def setContinuousListening(enabled):
    """Start or stop the optional hands-free voice capture loop."""
    global _continuous_thread

    enabled = bool(enabled)

    if enabled:
        if not _assistant_ready:
            return {
                "success": False,
                "enabled": False,
                "message": "Complete authentication before enabling continuous listening.",
            }

        with _continuous_thread_lock:
            if _continuous_thread is not None and _continuous_thread.is_alive():
                if _continuous_listening_event.is_set():
                    return {
                        "success": True,
                        "enabled": True,
                        "message": "Continuous listening is already active.",
                    }
                return {
                    "success": False,
                    "enabled": False,
                    "message": "The previous microphone session is still stopping. Try again shortly.",
                }

            if _command_lock.locked() or _microphone_lock.locked():
                return {
                    "success": False, "enabled": False,
                    "message": "Wait for the active request to finish before enabling voice mode.",
                }
            stop_event = threading.Event()
            _continuous_listening_event.set()
            _continuous_thread = threading.Thread(
                target=_continuous_listening_loop,
                args=(stop_event,),
                name="jarvis-continuous-listener",
                daemon=True,
            )
            _continuous_thread._jarvis_stop_event = stop_event
            _continuous_thread.start()

        return {
            "success": True,
            "enabled": True,
            "message": "Continuous listening enabled.",
        }

    _continuous_listening_event.clear()
    current = _presentation.active
    if current:
        current.silence.set()
    while True:
        try:
            _continuous_input_queue.get_nowait()
        except queue.Empty:
            break
    with _continuous_thread_lock:
        worker = _continuous_thread
        if worker is not None and worker.is_alive():
            # The worker checks this event between bounded microphone captures.
            worker_stop = getattr(worker, "_jarvis_stop_event", None)
            if worker_stop is not None:
                worker_stop.set()

    _safe_display(
        "setContinuousListeningStatus",
        False,
        "Paused",
    )
    return {
        "success": True,
        "enabled": False,
        "message": "Continuous listening paused.",
    }


@eel.expose
def briefingImage(uid, slot):
    if not _assistant_ready or not load_settings().get("online_briefings"):
        return ""
    return _presentation.image(uid, slot)


@eel.expose
def controlBriefing(uid, close=False):
    return _assistant_ready and _presentation.control(uid, close is True)


def _chat_metadata():
    try:
        profile = providers.active("chat")
        return profile.provider, profile.model
    except providers.ConfigurationError:
        return "unconfigured", ""


_connection_lock = threading.Lock()


@eel.expose
def aiConnection(operation, role, fields=None):
    if not is_assistant_ready() or role not in providers.ROLES:
        return {"success": False, "message": "Sign in before editing connections."}
    if not _connection_lock.acquire(blocking=False):
        return {"success": False, "message": "A connection operation is in progress."}
    try:
        if operation in ("save", "reset"):
            if not _command_lock.acquire(blocking=False):
                return {"success": False, "message": "Wait for the current command to finish."}
            try:
                return connections.operate(operation, role, fields)
            finally:
                _command_lock.release()
        if operation in ("list", "test"):
            # Do not stall the Eel socket while a remote model is loading.
            from gevent import get_hub
            return get_hub().threadpool.apply(connections.operate, (operation, role, fields))
        return connections.operate(operation, role, fields)
    finally:
        _connection_lock.release()


@eel.expose
def getSettings():
    """Return persistent JARVIS user settings."""
    try:
        return load_settings(strict=True)
    except Exception as exc:
        print(f"Settings API error: {exc}")
        return {"success": False}


@eel.expose
def saveSettings(settings):
    """Persist user settings and return the saved state."""
    try:
        if not isinstance(settings, dict):
            return {
                "success": False,
                "settings": load_settings(),
            }

        if settings.get("online_briefings") is True and not _assistant_ready:
            return {"success": False, "settings": load_settings()}
        saved = update_settings(settings, strict=True)
        if "online_briefings" in settings and not saved["online_briefings"]:
            _presentation.clear()
            _safe_display("hideBriefing")

        runtime_state = None
        if "continuous_listening" in settings and _assistant_ready:
            runtime_state = setContinuousListening(
                saved.get("continuous_listening", False)
            )

        return {
            "success": True,
            "settings": saved,
            "continuous_listening_state": runtime_state,
        }

    except Exception as exc:
        print(
            f"Settings save API error: {exc}"
        )

        return {
            "success": False,
            "settings": load_settings(),
        }


@eel.expose
def cancelChatChoices():
    state = get_interaction_state()
    if state.state_type == chat_recall.STATE:
        state.clear()


@eel.expose
def getConversationHistory(limit=20):
    """Return recent saved conversations for the history UI."""
    try:
        from engine.conversation import list_saved_conversations

        return list_saved_conversations(limit, strict=True)
    except Exception as exc:
        print(f"Conversation history error: {exc}")
        # Empty lists are successful reads. Keep storage failures distinct.
        return None


@eel.expose
def loadConversation(conversation_id):
    """
    Load a saved conversation into the active JARVIS session.

    Returns the complete saved conversation for the frontend
    while ConversationManager keeps only recent turns for LLM context.
    """
    try:
        from engine.conversation import load_saved_conversation

        if not isinstance(conversation_id, str) or not conversation_id:
            return {
                "success": False,
                "conversation_id": "",
                "messages": [],
            }

        # Both the active context and the viewer must use the same snapshot.
        turns = load_saved_conversation(conversation_id)
        if not conversation_manager.load_conversation(conversation_id, turns=turns):
            return {
                "success": False,
                "conversation_id": conversation_id,
                "messages": [],
            }

        # Pending selections/clarifications belong to the previous live turn,
        # not to a conversation loaded from history.
        get_interaction_state().clear()
        _presentation.clear()

        messages = []

        for turn in turns:
            user_text = turn.get(
                "user_text",
                "",
            )

            assistant_text = turn.get(
                "assistant_text",
                "",
            )

            if user_text:
                messages.append(
                    {
                        "role": "user",
                        "content": str(user_text),
                        "timestamp": turn.get("user_timestamp") or turn.get("timestamp"),
                    }
                )

            if assistant_text:
                messages.append(
                    {
                        "role": "assistant",
                        "content": str(assistant_text),
                        "timestamp": turn.get("assistant_timestamp") or turn.get("timestamp"),
                    }
                )

        return {
            "success": True,
            "conversation_id": conversation_id,
            "messages": messages,
        }

    except Exception as exc:
        print(
            f"Conversation load API error: {exc}"
        )

        return {
            "success": False,
            "conversation_id": conversation_id or "",
            "messages": [],
        }


@eel.expose
def startNewConversation():
    """Start a completely new active JARVIS conversation."""
    try:
        conversation_id = (
            conversation_manager.start_new_conversation()
        )
        get_interaction_state().clear()
        _presentation.clear()

        return {
            "success": True,
            "conversation_id": conversation_id,
            "messages": [],
        }

    except Exception as exc:
        print(
            f"New conversation error: {exc}"
        )

        return {
            "success": False,
            "conversation_id": "",
            "messages": [],
        }


# Shared process-safe audio control events.
_interrupt_event = None
_speaking_event = None
_mic_busy_event = None


def configure_audio_control(
    interrupt_event=None,
    speaking_event=None,
    mic_busy_event=None,
    continuous_listening_event=None,
    hotword_paused_event=None,
    ready_event=None,
    wake_event=None,
):
    """Configure shared audio-control events supplied by run.py."""
    global _interrupt_event
    global _speaking_event
    global _mic_busy_event
    global _continuous_listening_event
    global _hotword_paused_event, _ready_event

    _interrupt_event = interrupt_event
    _speaking_event = speaking_event
    _mic_busy_event = mic_busy_event
    if continuous_listening_event is not None:
        _continuous_listening_event = continuous_listening_event
    _hotword_paused_event = hotword_paused_event
    _ready_event = ready_event
    if wake_event is not None:
        threading.Thread(target=_dispatch_wakes, args=(wake_event,),
                         daemon=True, name="jarvis-wake-dispatch").start()


def _safe_display(fn, *args, **kwargs):
    try:
        f = getattr(eel, fn, None)

        if f:
            f(*args, **kwargs)

    except Exception:
        # swallow UI errors so speak/takecommand don't crash when UI isn't ready
        pass


def speak(
    text,
    display=True,
    language=None,
    respect_voice_setting=False,
    briefing_stop=None,
    briefing_started=None,
):
    """Speak text through TTS when voice responses are enabled."""
    if display:
        _safe_display(
            "receiverText",
            text,
        )

    if respect_voice_setting:
        settings = load_settings()

        if not settings.get(
            "voice_enabled",
            True,
        ):
            return False

    try:
        window = None
        if (respect_voice_setting and _assistant_ready and duplex.enabled()
                and threading.current_thread() is _continuous_thread
                and _continuous_listening_event.is_set()
                and all(event is not None for event in (
                    _interrupt_event, _speaking_event, _mic_busy_event, _hotword_paused_event
                ))
                and get_interaction_state().state_type != "authorization_confirmation"):
            window = duplex.PlaybackWindow(
                _speaking_event, _interrupt_event, _mic_busy_event,
                _hotword_paused_event, _continuous_listening_event, _microphone_lock,
            )
        output = window or _speaking_event
        interrupt = _interrupt_event
        if briefing_stop is not None:
            interrupt = briefing_session.Interrupt(interrupt, briefing_stop)
            output = briefing_session.Playback(output, briefing_started)
        interrupted = _tts_speak(
            text,
            language=language,
            interrupt_event=interrupt,
            speaking_event=output,
        )
        if briefing_stop is not None and briefing_stop.is_set():
            return True
        if interrupted and window is not None:
            reply = window.reply(text)
            if reply is not None and _continuous_listening_event.is_set():
                _continuous_input_queue.put(reply)
        return interrupted
    except Exception as exc:
        # Keep the already-rendered text answer usable when the audio device
        # or TTS engine fails. A voice failure must not discard the response.
        if briefing_stop is not None:
            briefing_stop.set()
        print(f"TTS failure: {type(exc).__name__}")
        _safe_display(
            "DisplayMessage",
            "Voice output is unavailable. The text response remains visible.",
        )
        return False


def takecommand(
    return_language=False,
    *,
    recognizer=None,
    listen_timeout=10,
    phrase_time_limit=6,
    calibrate=True,
    raise_on_capture_error=False,
):
    """Capture one utterance and automatically detect English/Hindi.

    Existing callers can keep using takecommand() -> string.
    The conversation flow can use takecommand(return_language=True) ->
    (query, detected_language).
    """
    r = recognizer or sr.Recognizer()
    if recognizer is None:
        r.pause_threshold = 1

    if not _microphone_lock.acquire(blocking=False):
        return ("", "") if return_language else ""
    if _mic_busy_event is not None:
        _mic_busy_event.set()

    try:
        if _hotword_paused_event is not None and not _hotword_paused_event.wait(2):
            raise RuntimeError("The wake listener did not release the microphone.")
        with sr.Microphone() as source:
            print("Listening ....")
            _safe_display(
                "DisplayMessage",
                "Listening ....",
            )

            if calibrate:
                r.adjust_for_ambient_noise(source)

            audio = r.listen(
                source,
                timeout=listen_timeout,
                phrase_time_limit=phrase_time_limit,
            )

        print("Recognizing ....")
        _safe_display(
            "DisplayMessage",
            "Recognizing ....",
        )

        query, language, confidence = transcribe_audio(
            audio
        )

        if not query:
            if return_language:
                return "", ""

            return ""

        if language not in {
            "en",
            "hi",
        }:
            print(
                "Detected unsupported language: "
                f"{language or 'unknown'}"
            )

            speak(
                "I currently support English and Hindi.",
                language="en",
            )

            if return_language:
                return "", ""

            return ""

        print(
            f"User Said: {query}"
        )

        print(f"Speech language: {language}")

        _safe_display(
            "animateRecognizedQuery",
            query,
        )

        if return_language:
            return query.lower(), language

        return query.lower()

    except sr.WaitTimeoutError:
        if return_language:
            return "", ""
        return ""

    except Exception as e:
        if raise_on_capture_error:
            raise

        print(
            "Speech recognition failure: "
            f"{type(e).__name__}: {e}"
        )
        _safe_display(
            "DisplayMessage",
            "Speech input failed. Please try speaking again or type your request.",
        )

        if return_language:
            return "", ""

        return ""

    finally:
        if _mic_busy_event is not None:
            _mic_busy_event.clear()
        _microphone_lock.release()


def _language_name(language):
    if language == "hi":
        return "Hindi"

    return "English"


def _handle_llm_failure(
    error,
    query,
    raw_transcript,
    response_language,
    is_voice_input,
):
    """Preserve the failed request and offer an explicit, safe retry."""
    state = get_interaction_state()
    previous_interaction = {
        "state_type": state.state_type,
        "prompt": state.prompt,
        "action_type": state.action_type,
        "candidates": list(state.candidates),
        "data": dict(state.data),
    } if state.has_state() else {}
    message = (
        "The AI service is not configured correctly. "
        "Your request is preserved; fix the configuration and say 'retry'."
        if error.category == "configuration"
        else
        "I couldn't get a reliable AI response. Your request is preserved "
        "in this conversation. Say 'retry' to try it again, or send a "
        "different request."
    )

    state.set(
        "llm_retry",
        prompt="say retry to repeat the preserved request, or send a new request",
        action_type="retry_llm_request",
        pending_request=str(query or ""),
        raw_transcript=str(raw_transcript or query or ""),
        language=response_language or "en",
        is_voice_input=bool(is_voice_input),
        error_category=error.category,
        previous_interaction_state=previous_interaction,
    )

    assistant_timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    conversation_manager.add_turn(
        str(query or raw_transcript or ""),
        message,
    )

    try:
        from engine.mongo_store import save_chat_turn

        save_chat_turn(
            str(query or raw_transcript or ""),
            message,
            model=_chat_metadata()[1],
            meta={
                "provider": _chat_metadata()[0],
                "error_category": error.category,
                "recovery": "pending_user_retry",
            },
            conversation_id=conversation_manager.conversation_id,
            user_timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            assistant_timestamp=assistant_timestamp,
            raw_user_text=str(raw_transcript or query or ""),
            interpreted_user_text=str(query or raw_transcript or ""),
            interpretation={
                "intent": "llm_error",
                "confidence": 0.0,
                "used_context": True,
            },
        )
    except Exception as persistence_error:
        print(f"LLM recovery history persistence unavailable: {persistence_error}")

    _safe_display(
        "assistantResponse",
        message,
        assistant_timestamp,
    )
    speak(
        message,
        language=response_language or "en",
    )


def _capture_pending_voice_reply(
    is_voice_input: bool,
    response_language: str = "en",
) -> tuple[str, str] | None:
    """Capture one immediate answer to a question JARVIS is waiting on.

    This is a bounded one-shot handoff, not a permanent listener. Continuous
    Listening already owns the microphone and captures the next phrase itself.
    """
    if not is_voice_input or _continuous_listening_event.is_set():
        return None

    listen_timeout = _bounded_env_float(
        "JARVIS_FOLLOWUP_LISTEN_TIMEOUT", 10.0, 1.0, 30.0
    )
    phrase_time_limit = _bounded_env_float(
        "JARVIS_FOLLOWUP_PHRASE_LIMIT", 8.0, 2.0, 20.0
    )
    print("Waiting for the user's answer; wake word is not required.")
    _safe_display("DisplayMessage", "Listening for your response...")
    _safe_display("ShowSiriWave")

    reply, language = takecommand(
        return_language=True,
        listen_timeout=listen_timeout,
        phrase_time_limit=phrase_time_limit,
    )
    reply = str(reply or "").strip()
    if not reply:
        # Pending state intentionally remains available for a later wake-word turn.
        return None

    return reply, (language or response_language or "en")


@eel.expose
def allCommands(message=1, *, voice_input=None, detected_language=None):
    # While hands-free mode is active, typed requests are queued for the same
    # serialized worker so they cannot race the microphone or be transcribed
    # from JARVIS's own TTS output. Manual microphone buttons are disabled by
    # the UI and rejected here as a second line of protection.
    if _continuous_listening_event.is_set() and voice_input is None:
        if message == 1:
            return {
                "success": False,
                "message": "Continuous listening is already active.",
            }
        if isinstance(message, str) and message.strip():
            _continuous_input_queue.put((
                message,
                detect_text_language(message),
                False,
            ))
            _safe_display(
                "DisplayMessage",
                "Request queued for continuous listening mode.",
            )
            return {"success": True, "queued": True}

    if not _command_lock.acquire(blocking=False):
        return {"success": False, "message": "Another command is in progress."}
    try:
        return _run_command(message, voice_input, detected_language)
    finally:
        _command_lock.release()


def _run_command(message, voice_input, detected_language):
    # Initial query comes either from the microphone or the text box. The
    # continuous-listener worker supplies an already captured voice transcript.
    is_voice_input = (
        message == 1 if voice_input is None else bool(voice_input)
    )
    if message == 1 and voice_input is not True:
        query, query_language = takecommand(
            return_language=True
        )

        print(
            f"Recognized query: {query}"
        )

    else:
        query = message
        query_language = (
            detected_language
            or detect_text_language(str(query))
        )

    # A previous model failure keeps its original request in ephemeral state.
    # Only an explicit retry replays that request; a different utterance starts
    # a new request and clears the stale retry state.
    retry_state = get_interaction_state()
    retry_replay = None
    retry_cancelled = False
    # Keep rich resource reports on the dedicated SiriWave response screen.
    # Other automation commands continue returning to the normal Oval HUD.
    keep_response_view = False
    retry_resolution = resolve_pending_retry(query, retry_state)
    if retry_resolution is not None:
        if retry_resolution.action == "retry":
            retry_replay = {
                "raw_transcript": retry_resolution.raw_transcript,
            }
            query = retry_resolution.pending_request
            query_language = retry_resolution.language or query_language
            is_voice_input = retry_resolution.is_voice_input
        elif retry_resolution.action == "cancel":
            retry_cancelled = True

    # Phase 3/5 conversation loop:
    # If an LLM response is interrupted by saying "Jarvis", the loop
    # listens for the next query and continues without another activation.
    followup_turns = 0
    maximum_automatic_followups = 3
    briefing_turns = 0

    def continue_with_pending_reply() -> bool:
        """Capture a bounded answer and continue this same command pipeline."""
        nonlocal query, query_language, is_voice_input, followup_turns
        if followup_turns >= maximum_automatic_followups:
            return False
        captured = _capture_pending_voice_reply(
            is_voice_input,
            query_language or "en",
        )
        if captured is None:
            return False
        query, query_language = captured
        is_voice_input = True
        followup_turns += 1
        print(
            f"Captured follow-up reply {followup_turns}/"
            f"{maximum_automatic_followups}: {query!r}"
        )
        return True

    while True:
        raw_transcript = str(query or "").strip()
        trace_id = new_interaction_trace_id()
        trace_started_at = time.perf_counter()
        record_interaction_trace(
            trace_id,
            "turn_started",
            input_channel="voice" if is_voice_input else "typed",
        )
        if retry_replay is not None:
            raw_transcript = str(
                retry_replay.get("raw_transcript") or raw_transcript
            ).strip()
            retry_replay = None
        user_timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        if query:
            _safe_display(
                "senderText",
                query,
                user_timestamp,
            )

        try:
            if retry_cancelled:
                record_interaction_trace(
                    trace_id, "turn_completed",
                    route="recovery", outcome="cancelled",
                    latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                )
                speak(
                    "Understood. I won't retry the previous request.",
                    language=query_language or "en",
                )
                break

            if query == "":
                record_interaction_trace(
                    trace_id, "turn_completed",
                    route="unknown", outcome="failed",
                    latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                )
                speak(
                    "I didn't catch that. Please try again.",
                    language="en",
                )
                break

            # Resolve only the user's literal words. History titles and replies
            # to this picker must never be interpreted as desktop commands.
            pending = get_interaction_state()
            if (_assistant_ready and retry_resolution is None
                    and raw_transcript == str(query).strip()):
                recall = chat_recall.resolve(
                    raw_transcript, pending, conversation_manager.conversation_id,
                    getConversationHistory,
                )
                if recall:
                    _presentation.clear()
                    prompt = recall.prompt
                    if recall.selected:
                        result = loadConversation(recall.selected["conversation_id"])
                        if result["success"]:
                            _safe_display("resumeSavedChat", recall.selected["title"], result)
                            speak("I've reopened that conversation.", display=False,
                                  language="en", respect_voice_setting=True)
                        else:
                            prompt = "I couldn't reopen that conversation. Try opening it from History."
                    if recall.choices:
                        _safe_display("showChatChoices", prompt, list(recall.choices))
                    if prompt:
                        speak(prompt, display=not recall.choices, language="en",
                              respect_voice_setting=True)
                    record_interaction_trace(
                        trace_id, "turn_completed",
                        route="clarification" if recall.choices else "conversation",
                        outcome="clarification" if recall.choices else "success",
                        latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                    )
                    if recall.choices and continue_with_pending_reply():
                        if _assistant_ready and pending.state_type == chat_recall.STATE:
                            continue
                    break

            # Require an explicit user request. An interpreted command, image
            # response, or implicit retry cannot silently request a capture.
            sources = vision.requested_sources(raw_transcript)
            if sources:
                _presentation.clear()
                preference = load_settings().get("response_language", "auto")
                language = preference if preference in {"en", "hi"} else query_language
                answer = vision.handle_question(
                    raw_transcript, language, sources, _assistant_ready, execute_action,
                )
                # Escape visual output using the plain-text renderer and never
                # feed it into the router, conversation, traces or memory.
                _safe_display("receiverText", answer)
                speak(answer, display=False, language=language, respect_voice_setting=True)
                break

            # Briefings use the original utterance only. A pending permission,
            # file selection or retry always keeps precedence over short replies.
            request = None
            if (_assistant_ready and not pending.has_state() and retry_resolution is None
                    and raw_transcript == str(query).strip()):
                prefs = load_settings()
                online = prefs.get("online_briefings") is True
                current = _presentation.active
                request = briefings.interpret(raw_transcript, current.board if current else None, online)
            if request:
                result = "success"
                if request.kind == "dismiss":
                    _presentation.clear()
                    if _continuous_listening_event.is_set():
                        setContinuousListening(False)
                        update_settings({"continuous_listening": False})
                    _safe_display("hideBriefing")
                    _safe_display("briefingGreeting", "Standing by.")
                    speak("Standing by, sir.", display=False, language="en", respect_voice_setting=True)
                elif request.kind == "greet":
                    _safe_display("briefingGreeting", "For you, sir. Always.")
                    speak("For you, sir. Always.", display=False, language="en", respect_voice_setting=True)
                elif not online:
                    speak("Enable online briefings in Settings to look up public topics and images.",
                          language="en", respect_voice_setting=True)
                else:
                    read = prefs.get("voice_enabled", True) and _environment_flag("JARVIS_TTS_ENABLED")
                    result = _presentation.run(request, _safe_display, speak, read,
                                               threading.current_thread() is _continuous_thread)
                record_interaction_trace(
                    trace_id, "turn_completed", route="conversation", outcome=result,
                    latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                )
                if (online and is_voice_input and request.kind != "dismiss"
                        and result in {"success", "interrupted"} and briefing_turns < 5
                        and threading.current_thread() is not _continuous_thread):
                    reply = _presentation.capture_reply(_capture_pending_voice_reply)
                    if reply and _assistant_ready and not _is_stop_listening_request(reply[0]):
                        query, query_language = reply
                        briefing_turns += 1
                        continue
                break
            _presentation.clear()

            # A clear rejection cancels only the outstanding confirmation.
            # It is handled before interpretation so "no" cannot become an
            # accidental affirmative or be routed as an automation command.
            current_state = get_interaction_state()
            if (
                current_state.state_type == "confirmation"
                and is_clear_negative_confirmation(raw_transcript)
            ):
                cancellation_response = "Understood. I won't proceed with that request."
                current_state.clear()
                conversation_manager.add_turn(
                    raw_transcript,
                    cancellation_response,
                )
                assistant_timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                try:
                    from engine.mongo_store import save_chat_turn

                    save_chat_turn(
                        raw_transcript,
                        cancellation_response,
                        conversation_id=conversation_manager.conversation_id,
                        user_timestamp=user_timestamp,
                        assistant_timestamp=assistant_timestamp,
                        raw_user_text=raw_transcript,
                        interpreted_user_text=raw_transcript,
                        interpretation={
                            "intent": "cancellation",
                            "confidence": 1.0,
                            "used_context": True,
                        },
                    )
                except Exception as persistence_error:
                    print(f"Confirmation cancellation persistence unavailable: {persistence_error}")

                _safe_display(
                    "assistantResponse",
                    cancellation_response,
                    assistant_timestamp,
                )
                speak(
                    cancellation_response,
                    language=query_language or "en",
                )
                break

            # Phase 8.1: preserve the raw utterance and interpret only when
            # context, pending state, memory, or a target-sensitive request
            # makes interpretation useful. Clear known application launches
            # stay on the deterministic fast path.
            interpretation = None
            turn_context = build_turn_intelligence_context(
                query,
                conversation_manager,
            )
            memory_context = turn_context.memory_context
            profile_context = turn_context.profile_context
            conversation_context = turn_context.interpreter_conversation_context
            interaction_context = turn_context.interaction_context

            should_interpret = should_interpret_query(
                query,
                conversation_context=conversation_context,
                memory_context=memory_context,
                profile_context=profile_context,
                interaction_state=interaction_context,
                is_voice_input=is_voice_input,
            )

            interpretation_started_at = time.perf_counter()
            if should_interpret:
                try:
                    interpretation = interpret_query(
                        raw_transcript,
                        conversation_context=conversation_context,
                        interaction_state=interaction_context,
                        memory_context=memory_context,
                        profile_context=profile_context,
                        language=query_language or "en",
                    )
                except LLMRequestError as error:
                    record_interaction_trace(
                        trace_id, "llm_failure",
                        route="interpretation",
                        outcome=(
                            "timeout" if error.category == "timeout"
                            else "configuration" if error.category == "configuration"
                            else "rate_limit" if error.category == "rate_limit"
                            else "provider_error"
                        ),
                        error_category=error.category,
                        provider=_chat_metadata()[0],
                        latency_ms=(time.perf_counter() - interpretation_started_at) * 1000.0,
                    )
                    # Do not discard a pending selection/clarification when the
                    # interpreter cannot reach its model. Keep the original
                    # request available for an explicit retry.
                    _handle_llm_failure(
                        error,
                        raw_transcript,
                        raw_transcript,
                        query_language or "en",
                        is_voice_input,
                    )
                    break

                record_interaction_trace(
                    trace_id, "interpretation_completed",
                    interpretation_used=True,
                    interpretation_confidence=interpretation.confidence,
                    intent=interpretation.intent,
                    intent_source="context_interpreter",
                    route="interpretation",
                    outcome="success",
                    latency_ms=(time.perf_counter() - interpretation_started_at) * 1000.0,
                )
                print(
                    "Context interpretation: "
                    f"{interpretation.interpreted_query!r} "
                    f"(intent={interpretation.intent})"
                )

                if interpretation.needs_clarification:
                    clarification = (
                        interpretation.clarification_question
                        or "Could you clarify what you mean?"
                    )
                    record_interaction_trace(
                        trace_id, "clarification_requested",
                        interpretation_used=True,
                        interpretation_confidence=interpretation.confidence,
                        intent="clarification",
                        intent_source="context_interpreter",
                        route="clarification",
                        outcome="clarification",
                    )
                    # Retain the pending clarification so the next utterance
                    # is interpreted as its answer, not as an unrelated command.
                    get_interaction_state().set(
                        "clarification",
                        prompt=clarification,
                        raw_transcript=raw_transcript,
                        candidate_query=interpretation.interpreted_query,
                    )
                    speak(
                        clarification,
                        language=query_language or "en",
                    )
                    record_interaction_trace(
                        trace_id, "turn_completed",
                        route="clarification", outcome="clarification",
                        latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                    )
                    if continue_with_pending_reply():
                        continue
                    break

                current_state = get_interaction_state()
                if current_state.state_type == "clarification":
                    try:
                        minimum_confidence = float(
                            os.getenv(
                                "JARVIS_INTERPRETATION_MIN_CONFIDENCE",
                                "0.70",
                            )
                        )
                    except (TypeError, ValueError):
                        minimum_confidence = 0.70

                    if (
                        interpretation.confidence < minimum_confidence
                        or interpretation.intent == "unknown"
                    ):
                        # Do not drop pending clarification state after an
                        # interpreter failure or uncertain answer.
                        speak(
                            current_state.prompt
                            or "I still need you to clarify that request.",
                            language=query_language or "en",
                        )
                        record_interaction_trace(
                            trace_id, "clarification_requested",
                            interpretation_used=True,
                            interpretation_confidence=interpretation.confidence,
                            intent="clarification",
                            intent_source="pending_clarification",
                            route="clarification",
                            outcome="clarification",
                        )
                        record_interaction_trace(
                            trace_id, "turn_completed",
                            route="clarification", outcome="clarification",
                            latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                        )
                        if continue_with_pending_reply():
                            continue
                        break

                if current_state.state_type == "confirmation":
                    if is_clear_affirmative_confirmation(raw_transcript):
                        try:
                            minimum_confidence = float(
                                os.getenv(
                                    "JARVIS_INTERPRETATION_MIN_CONFIDENCE",
                                    "0.70",
                                )
                            )
                        except (TypeError, ValueError):
                            minimum_confidence = 0.70

                        if (
                            interpretation.confidence < minimum_confidence
                            or interpretation.query.strip().casefold() == raw_transcript.casefold()
                            or is_clear_affirmative_confirmation(interpretation.query)
                        ):
                            # Never route a bare "yes/do it" when the target action
                            # could not be recovered with sufficient confidence.
                            speak(
                                "I couldn't safely determine which action you are approving. "
                                + (current_state.prompt or "Please state the action you want me to take."),
                                language=query_language or "en",
                            )
                            record_interaction_trace(
                                trace_id, "clarification_requested",
                                interpretation_used=True,
                                interpretation_confidence=interpretation.confidence,
                                intent="clarification",
                                intent_source="pending_confirmation",
                                route="clarification",
                                outcome="clarification",
                            )
                            record_interaction_trace(
                                trace_id, "turn_completed",
                                route="clarification", outcome="clarification",
                                latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                            )
                            if continue_with_pending_reply():
                                continue
                            break
                        current_state.clear()
                    else:
                        # A complete new request supersedes the pending question;
                        # its relevant history remains available to the interpreter.
                        current_state.clear()

                query = interpretation.query
                # A previous clarification has now received a sufficiently
                # confident answer, so its temporary state can be cleared.
                if current_state.state_type == "clarification":
                    current_state.clear()
            else:
                record_interaction_trace(
                    trace_id, "interpretation_completed",
                    interpretation_used=False,
                    intent_source="deterministic_fast_path",
                    route="interpretation",
                    outcome="success",
                    latency_ms=(time.perf_counter() - interpretation_started_at) * 1000.0,
                )

            intent_result = classify_intent(
                query,
                raw_text=raw_transcript,
                interpretation=interpretation,
                interaction_state=get_interaction_state(),
                voice_input=is_voice_input,
            )
            record_interaction_trace(
                trace_id, "intent_classified",
                interpretation_used=interpretation is not None,
                interpretation_confidence=(
                    interpretation.confidence if interpretation is not None else None
                ),
                intent=intent_result.intent.value,
                intent_source=intent_result.source,
                route=(
                    "automation" if intent_result.should_route_automation
                    else "clarification" if intent_result.intent.value == "clarification"
                    else "conversation"
                ),
            )
            print(
                "Semantic intent: "
                f"{intent_result.intent.value} "
                f"(source={intent_result.source})"
            )
            # Use the classifier's preserved/corrected query consistently
            # for both routing and the conversational response path.
            query = intent_result.normalized_query or query

            # Classification selects the pathway only. The deterministic
            # router still constructs AutomationAction objects, and the
            # existing executor remains responsible for authorization.
            if (
                getattr(intent_result, "needs_clarification", False)
                and getattr(intent_result, "source", "") in {
                    "voice_interpretation_unresolved",
                    "unanchored_reference",
                }
            ):
                if (
                    getattr(intent_result, "reason", "")
                    == "bare demonstrative target has no active selection"
                ):
                    clarification = "Which item are you referring to?"
                else:
                    clarification = (
                        interpretation.clarification_question
                        if interpretation is not None
                        else ""
                    ) or "I couldn't confidently identify that command. Please repeat it."
                record_interaction_trace(
                    trace_id, "clarification_requested",
                    interpretation_used=interpretation is not None,
                    interpretation_confidence=(
                        interpretation.confidence if interpretation is not None else None
                    ),
                    intent="clarification",
                    intent_source=getattr(
                        intent_result, "source", "voice_interpretation_unresolved"
                    ),
                    route="clarification",
                    outcome="clarification",
                )
                get_interaction_state().set(
                    "clarification",
                    prompt=clarification,
                    raw_transcript=raw_transcript,
                    candidate_query=(
                        interpretation.query
                        if interpretation is not None
                        and getattr(intent_result, "source", "")
                        != "unanchored_reference"
                        else ""
                    ),
                )
                speak(
                    clarification,
                    language=query_language or "en",
                )
                record_interaction_trace(
                    trace_id, "turn_completed",
                    route="clarification", outcome="clarification",
                    latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                )
                if continue_with_pending_reply():
                    continue
                break

            automation_action = (
                route_command(intent_result.normalized_query or query)
                if intent_result.should_route_automation
                else None
            )

            if automation_action is not None:
                try:
                    automation_action = complete_action(
                        automation_action
                    )

                    if automation_action is None:
                        break

                    automation_result = execute_action(
                        automation_action
                    )
                except Exception as automation_error:
                    record_interaction_trace(
                        trace_id, "automation_completed",
                        route="automation",
                        action_type=getattr(automation_action, "action_type", ""),
                        outcome="failed",
                        error_category="automation_execution",
                    )
                    # Clear stale dialogue state so the user cannot accidentally
                    # answer an old selection/confirmation after execution failed.
                    get_interaction_state().clear()
                    # Do not claim success or automatically repeat an action
                    # when an exception leaves its final execution state uncertain.
                    print(
                        "Automation execution failure: "
                        f"{type(automation_error).__name__}"
                    )
                    recovery_message = (
                        "I couldn't verify whether that desktop action completed. "
                        "Please check the target before asking me to repeat it."
                    )
                    assistant_timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                    conversation_manager.add_turn(
                        query,
                        recovery_message,
                    )
                    try:
                        from engine.mongo_store import save_chat_turn

                        save_chat_turn(
                            query,
                            recovery_message,
                            meta={
                                "error_category": "automation_execution_uncertain",
                                "action_type": getattr(automation_action, "action_type", "unknown"),
                            },
                            conversation_id=conversation_manager.conversation_id,
                            user_timestamp=user_timestamp,
                            assistant_timestamp=assistant_timestamp,
                            raw_user_text=raw_transcript,
                            interpreted_user_text=query,
                        )
                    except Exception as persistence_error:
                        print(f"Automation recovery persistence unavailable: {persistence_error}")

                    _safe_display(
                        "assistantResponse",
                        recovery_message,
                        assistant_timestamp,
                    )
                    speak(
                        recovery_message,
                        language=query_language or "en",
                    )
                    record_interaction_trace(
                        trace_id, "turn_completed",
                        route="automation", outcome="failed",
                        latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                    )
                    break

                record_interaction_trace(
                    trace_id, "automation_completed",
                    route="automation",
                    action_type=automation_action.action_type,
                    outcome="success" if automation_result.get("success") else "failed",
                    latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                )
                if automation_action.action_type == "discover_system_resources":
                    # Match the established JARVIS response lifecycle: keep
                    # Oval hidden and leave the separate SiriWave response view
                    # visible after TTS completes.
                    keep_response_view = True
                    # Also enforce the response-screen transition for commands
                    # submitted by the continuous-listening worker, which may
                    # not have passed through the manual microphone button.
                    _safe_display("ShowSiriWave")
                    # Long inventories belong in the rich response card. Do not
                    # send them through receiverText, which mirrors raw text onto
                    # the large HUD status line.
                    report = str(
                        automation_result.get("message")
                        or "System resource discovery did not return a report."
                    )
                    _safe_display("assistantResponse", report)
                    voice_message = (
                        automation_result.get(
                            "spoken_message",
                            "Resource discovery completed.",
                        )
                        if automation_result.get("success")
                        else report
                    )
                    speak(
                        voice_message,
                        display=False,
                        language=query_language or "en",
                    )

                elif automation_result.get("success"):
                    if automation_action.action_type == "read_application":
                        # Show the extracted text in the UI, but keep TTS concise.
                        _safe_display(
                            "receiverText",
                            automation_result.get("message", ""),
                        )
                        speak(
                            automation_result.get(
                                "spoken_message",
                                "I read the visible application text and displayed it.",
                            ),
                            display=False,
                            language=query_language or "en",
                        )
                    elif (
                        automation_action.action_type
                        == "find_file"
                        and automation_result.get("message")
                    ):
                        speak(
                            automation_result.get(
                                "message",
                                "Action completed successfully.",
                            ),
                            display=False,
                        )
                    else:
                        speak(
                            automation_result.get(
                                "message",
                                "Action completed successfully.",
                            )
                        )

                else:
                    speak(
                        automation_result.get(
                            "message",
                            "The action could not be completed.",
                        )
                    )

                if automation_result.get("success"):
                    summary_only_actions = {
                        "read_application",
                        "discover_system_resources",
                    }
                    action_message = str(
                        automation_result.get(
                            "summary" if automation_action.action_type in summary_only_actions else "message",
                            "Action completed successfully.",
                        )
                    )
                    try:
                        # Application text can contain private document content. Keep
                        # it in the immediate UI response, not durable long-term memory.
                        if automation_action.action_type != "read_application":
                            record_episode(
                                query,
                                outcome=action_message,
                                action_type=automation_action.action_type,
                                conversation_id=conversation_manager.conversation_id,
                                metadata={
                                    "action_type": automation_action.action_type,
                                    "raw_transcript": raw_transcript,
                                    "interpreted_query": query,
                                    "interpretation_confidence": (
                                        interpretation.confidence
                                        if interpretation is not None
                                        else None
                                    ),
                                },
                            )
                        # The conversation context uses the understood request;
                        # the original transcript is retained in memory metadata.
                        conversation_manager.add_turn(
                            query,
                            action_message,
                        )
                    except Exception as memory_error:
                        print(
                            "Action memory recording unavailable: "
                            f"{memory_error}"
                        )

                record_interaction_trace(
                    trace_id, "turn_completed",
                    route="automation",
                    outcome="success" if automation_result.get("success") else "failed",
                    latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                )
                break

            if intent_result.should_route_automation and is_legacy_open_command(query):
                from engine.features import openCommand

                openCommand(query)

            elif intent_result.should_route_automation and is_legacy_youtube_command(query):
                from engine.features import PlayYoutube

                PlayYoutube(query)

            elif intent_result.should_route_automation and is_legacy_message_command(query):
                from engine.features import (
                    findContact,
                    whatsApp,
                    makeCall,
                    sendMessage,
                )

                contact_no, name = findContact(
                    query
                )

                if contact_no == 0:
                    speak(
                        "I could not find that contact."
                    )
                    break

                speak(
                    "Sir, Which mode you would like "
                    "to use WhatsApp or Mobile?"
                )

                preference = takecommand()

                print(
                    f"Call/message preference: "
                    f"{preference}"
                )

                if "mobile" in preference:
                    if (
                        "send message" in query
                        or "send sms" in query
                    ):
                        speak(
                            "What message to send, Sir?"
                        )

                        message = takecommand()

                        sendMessage(
                            message,
                            contact_no,
                            name,
                        )

                    elif "phone call" in query:
                        makeCall(
                            name,
                            contact_no,
                        )

                    else:
                        speak(
                            "Please try again."
                        )

                elif "whatsapp" in preference:
                    message = ""

                    if "send message" in query:
                        message = "message"

                        speak(
                            "What message to send, Sir?"
                        )

                        query = takecommand()

                    elif "phone call" in query:
                        message = "call"

                    else:
                        message = "video call"

                    whatsApp(
                        contact_no,
                        query,
                        message,
                        name,
                    )

                else:
                    speak(
                        "I didn't recognize the mode. "
                        "Please say WhatsApp or Mobile."
                    )

            else:
                from engine.mongo_store import save_chat_turn

                print(
                    "Sending request to the selected chat model…"
                )

                _safe_display(
                    "DisplayMessage",
                    "Thinking...",
                )

                settings = load_settings()

                configured_language = settings.get(
                    "response_language",
                    "auto",
                )

                response_language = query_language

                if configured_language in {
                    "en",
                    "hi",
                }:
                    response_language = (
                        configured_language
                    )

                language_name = _language_name(
                    response_language
                )

                context_section = turn_context.response_context

                enhanced_prompt = build_jarvis_prompt(
                    query,
                    language_name,
                    context_section,
                )

                llm_started_at = time.perf_counter()
                try:
                    response = ask_llm(
                        enhanced_prompt
                    )
                except LLMRequestError as error:
                    record_interaction_trace(
                        trace_id, "llm_failure",
                        route="conversation",
                        outcome=(
                            "timeout" if error.category == "timeout"
                            else "configuration" if error.category == "configuration"
                            else "rate_limit" if error.category == "rate_limit"
                            else "provider_error"
                        ),
                        error_category=error.category,
                        provider=_chat_metadata()[0],
                        model=_chat_metadata()[1],
                        latency_ms=(time.perf_counter() - llm_started_at) * 1000.0,
                    )
                    _handle_llm_failure(
                        error,
                        query,
                        raw_transcript,
                        response_language,
                        is_voice_input,
                    )
                    break

                record_interaction_trace(
                    trace_id, "response_generated",
                    route="conversation",
                    outcome="success",
                    provider=_chat_metadata()[0],
                    model=_chat_metadata()[1],
                    latency_ms=(time.perf_counter() - llm_started_at) * 1000.0,
                )
                assistant_timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")

                print(
                    "JARVIS:",
                    response,
                )

                try:
                    save_chat_turn(
                        query,
                        response,
                        model=_chat_metadata()[1],
                        meta={
                            "language": (
                                query_language
                                or "en"
                            ),
                            "provider": _chat_metadata()[0],
                        },
                        conversation_id=(
                            conversation_manager
                            .conversation_id
                        ),
                        user_timestamp=user_timestamp,
                        assistant_timestamp=assistant_timestamp,
                        raw_user_text=raw_transcript,
                        interpreted_user_text=query,
                        interpretation=(
                            {
                                "intent": interpretation.intent,
                                "confidence": interpretation.confidence,
                                "used_context": interpretation.used_context,
                            }
                            if interpretation is not None
                            else {
                                "intent": "unmodified",
                                "confidence": 1.0,
                                "used_context": False,
                            }
                        ),
                    )

                except Exception as e:
                    print(
                        f"Database save error: {e}"
                    )

                conversation_manager.add_turn(
                    query,
                    response,
                )

                if assistant_requests_confirmation(response):
                    # Persist a pending approval so the answer is interpreted
                    # against the right task rather than as a standalone request.
                    get_interaction_state().set(
                        "confirmation",
                        prompt=response,
                        action_type="confirm_previous_task",
                        pending_request=query,
                    )
                elif assistant_requests_user_reply(response):
                    # General reply-seeking questions also establish state so a
                    # short answer continues this task rather than starting anew.
                    get_interaction_state().set(
                        "clarification",
                        prompt=response,
                        action_type="conversation_followup",
                        pending_request=query,
                    )

                _safe_display(
                    "assistantResponse",
                    response,
                    assistant_timestamp,
                )

                interrupted = speak(
                    response,
                    display=False,
                    language=response_language,
                    respect_voice_setting=True,
                )

                # Run selective durable-memory extraction after the response
                # has been displayed/spoken, so memory maintenance does not
                # delay the user's current answer.
                try:
                    extract_memories_from_turn(
                        raw_transcript,
                        response,
                        conversation_id=conversation_manager.conversation_id,
                    )
                except Exception as memory_error:
                    print(
                        "Long-term memory extraction unavailable: "
                        f"{memory_error}"
                    )

                if interrupted:
                    record_interaction_trace(
                        trace_id, "turn_interrupted",
                        route="conversation", outcome="interrupted",
                        latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                    )
                    if threading.current_thread() is _continuous_thread:
                        # The continuous worker consumes any captured AEC reply
                        # exactly once. A plain wake hit resumes normal capture.
                        break
                    print("Speech was interrupted by the JARVIS hotword.")

                    _safe_display(
                        "ShowSiriWave"
                    )

                    time.sleep(
                        0.15
                    )

                    print(
                        "Listening for the next query..."
                    )

                    _safe_display(
                        "DisplayMessage",
                        "Listening for your next query...",
                    )

                    query, query_language = takecommand(
                        return_language=True
                    )

                    if query == "":
                        speak(
                            "I didn't catch that. "
                            "Please try again.",
                            language="en",
                        )
                        break

                    continue

                print(
                    "Speech completed normally."
                )
                record_interaction_trace(
                    trace_id, "turn_completed",
                    route="conversation", outcome="success",
                    latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
                )

                if get_interaction_state().state_type in {
                    "clarification", "confirmation"
                } and continue_with_pending_reply():
                    continue

            break

        except Exception as e:
            record_interaction_trace(
                trace_id, "turn_completed",
                route="unknown", outcome="failed",
                error_category="unexpected",
                latency_ms=(time.perf_counter() - trace_started_at) * 1000.0,
            )
            print(
                f"Error in allCommands: {e}"
            )

            speak(
                "There was an error processing your command",
                language="en",
            )

            break

    if not keep_response_view:
        _safe_display(
            "ShowHood"
        )


if __name__ == "__main__":
    pass
