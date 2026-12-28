"""Real command/TTS handoff with simulated Windows AEC blocks."""
from contextlib import contextmanager
import queue
import sys
import threading
from types import SimpleNamespace

import pytest

from engine import command, duplex, stt, wake_word


def test_clean_interruption_transcribed_locally_and_queued_once(monkeypatch):
    for name in ("_interrupt_event", "_speaking_event", "_mic_busy_event",
                 "_hotword_paused_event", "_continuous_listening_event"):
        monkeypatch.setattr(command, name, threading.Event())
    command._continuous_listening_event.set()
    command._hotword_paused_event.set()
    monkeypatch.setattr(command, "_assistant_ready", True)
    monkeypatch.setattr(command, "_continuous_thread", threading.current_thread())
    monkeypatch.setattr(command, "_continuous_input_queue", queue.Queue())
    monkeypatch.setattr(command, "load_settings", lambda: {"voice_enabled": True})
    monkeypatch.setattr(duplex, "enabled", lambda: True)
    monkeypatch.setattr(command, "takecommand", lambda **kw: pytest.fail("second microphone"))
    monkeypatch.setattr(wake_word, "create_detector", lambda: SimpleNamespace(
        delete=lambda: None, process=lambda _: -1, frame_length=512))
    monkeypatch.setitem(sys.modules, "webrtcvad", SimpleNamespace(Vad=lambda _: SimpleNamespace(
        is_speech=lambda pcm, rate: any(pcm))))
    monkeypatch.setenv("JARVIS_STT_ENABLED", "1")
    monkeypatch.setattr(stt, "_transcribe_google_fallback", lambda _: pytest.fail("cloud fallback"))
    captured = []

    @contextmanager
    def fake_capture(callback):
        assert command._mic_busy_event.is_set()
        for level in [0.05] * 15 + [0.0] * 32:
            callback(SimpleNamespace(
                state=SimpleNamespace(alignment_epoch=1, echo_path_reset_count=0,
                                      echo_path_ready=True, echo_path_quality_ready=True),
                reference_present=True, microphone_present=True,
                microphone_clean=(level,) * 960,
            ))
        yield SimpleNamespace(raise_if_failed=lambda: None)

    def fake_local(audio):
        assert not command._mic_busy_event.is_set()
        captured.append((audio.sample_rate, audio.sample_width))
        return "Change the topic", "en", 0.98

    def play(text, *, speaking_event, interrupt_event, **kwargs):
        speaking_event.set()
        hit = interrupt_event.wait(2)
        speaking_event.clear()
        interrupt_event.clear()
        return hit

    monkeypatch.setattr(stt, "_transcribe_local", fake_local)
    monkeypatch.setattr(duplex, "_make_capture", fake_capture)
    monkeypatch.setattr(command, "_tts_speak", play)
    assert command.speak("The earlier question was about space.", display=False,
                         respect_voice_setting=True)
    assert captured == [(48000, 2)]
    assert command._continuous_input_queue.get_nowait() == ("Change the topic", "en", True)
    assert command._continuous_input_queue.empty()
    assert not command._microphone_lock.locked()


def test_microphone_never_opens_without_wake_release(monkeypatch):
    monkeypatch.setattr(command, "_mic_busy_event", threading.Event())
    monkeypatch.setattr(command, "_hotword_paused_event", SimpleNamespace(wait=lambda _: False))
    monkeypatch.setattr(command.sr, "Microphone", lambda: pytest.fail("overlapping streams"))
    with pytest.raises(RuntimeError, match="release"):
        command.takecommand(raise_on_capture_error=True)
    assert not command._mic_busy_event.is_set()
    assert not command._microphone_lock.locked()


def test_live_command_cannot_be_reentered_by_wake_event(monkeypatch):
    lock = threading.Lock()
    monkeypatch.setattr(command, "_command_lock", lock)
    monkeypatch.setattr(command, "_continuous_listening_event", threading.Event())
    monkeypatch.setattr(command, "takecommand", lambda **kw: pytest.fail("second listener"))
    with lock:
        assert not command.allCommands()["success"]
