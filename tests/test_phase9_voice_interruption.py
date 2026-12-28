"""Phase 9.2 regression tests for the TTS interruption contract."""

from __future__ import annotations

import sys
import threading
from types import SimpleNamespace

import pytest

from engine import duplex, settings_store, tts, wake_word


class FakeMusic:
    def __init__(self, interrupt_event=None, speaking_event=None, interrupt=False):
        self.interrupt_event = interrupt_event
        self.speaking_event = speaking_event
        self.interrupt = interrupt
        self.poll_count = 0
        self.loaded_path = None
        self.play_calls = 0
        self.stop_calls = 0
        self.unload_calls = 0

    def load(self, path):
        self.loaded_path = path

    def play(self):
        self.play_calls += 1

    def get_busy(self):
        self.poll_count += 1
        if self.interrupt:
            assert self.speaking_event.is_set()
            self.interrupt_event.set()
            return True
        return self.poll_count == 1

    def stop(self):
        self.stop_calls += 1

    def unload(self):
        self.unload_calls += 1


class FakeMixer:
    def __init__(self, music):
        self.music = music
        self.init_calls = 0

    def init(self):
        self.init_calls += 1


class FakePygame:
    def __init__(self, music):
        self.mixer = FakeMixer(music)


def configure_fake_audio(monkeypatch, music):
    pygame = FakePygame(music)
    monkeypatch.setattr(tts, "pygame", pygame)
    monkeypatch.setattr(tts, "_mixer_initialized", False)
    monkeypatch.setattr(tts.time, "sleep", lambda _seconds: None)
    return pygame


def test_tts_playback_stops_when_shared_interrupt_event_is_set(monkeypatch):
    interrupt_event = threading.Event()
    speaking_event = threading.Event()
    music = FakeMusic(
        interrupt_event=interrupt_event,
        speaking_event=speaking_event,
        interrupt=True,
    )
    pygame = configure_fake_audio(monkeypatch, music)

    interrupted = tts._play_with_interrupt(
        "response.wav",
        interrupt_event=interrupt_event,
        speaking_event=speaking_event,
    )

    assert interrupted is True
    assert music.loaded_path == "response.wav"
    assert music.play_calls == 1
    assert music.stop_calls >= 1
    assert music.unload_calls == 1
    assert pygame.mixer.init_calls == 1
    assert speaking_event.is_set() is False
    assert interrupt_event.is_set() is False


def test_tts_playback_finishes_normally_without_interrupt(monkeypatch):
    interrupt_event = threading.Event()
    speaking_event = threading.Event()
    music = FakeMusic(
        interrupt_event=interrupt_event,
        speaking_event=speaking_event,
    )
    configure_fake_audio(monkeypatch, music)

    interrupted = tts._play_with_interrupt(
        "response.wav",
        interrupt_event=interrupt_event,
        speaking_event=speaking_event,
    )

    assert interrupted is False
    assert music.play_calls == 1
    assert music.unload_calls == 1
    assert speaking_event.is_set() is False
    assert interrupt_event.is_set() is False


def block(level=0.05, ready=True, epoch=0):
    return SimpleNamespace(
        microphone_clean=(level,) * 960, microphone_present=True, reference_present=True,
        state=SimpleNamespace(echo_path_ready=ready, echo_path_quality_ready=ready, alignment_epoch=epoch,
                              echo_path_reset_count=0),
    )


class Speech:
    def is_speech(self, pcm, rate):
        assert rate == 48000 and len(pcm) == 1920
        return True


def test_no_speech_trigger_without_both_flags_and_windows(monkeypatch):
    monkeypatch.setattr(duplex, "os", SimpleNamespace(name="nt", getenv=duplex.os.getenv))
    monkeypatch.delenv("JARVIS_AEC_HARDWARE_VERIFIED", raising=False)
    monkeypatch.setenv("JARVIS_SPEECH_BARGE_IN", "1")
    assert not duplex.enabled()
    monkeypatch.setenv("JARVIS_AEC_HARDWARE_VERIFIED", "1")
    assert duplex.enabled()
    monkeypatch.setenv("JARVIS_SPEECH_BARGE_IN", "0")
    assert not duplex.enabled()


def test_no_trigger_before_echo_quality_or_on_brief_noises():
    phrase = duplex.Phrase(Speech(), threading.Event())
    for _ in range(30):
        phrase.accept(block(ready=False))
    for _ in range(7):
        phrase.accept(block())
    for _ in range(80):
        phrase.accept(block(0.001))
    assert not phrase.interrupt.is_set()
    assert not phrase.audio


def test_double_talk_uses_preroll_and_stops_at_silence():
    phrase = duplex.Phrase(Speech(), threading.Event())
    for _ in range(10):
        phrase.accept(block(0))
    for _ in range(8):
        phrase.accept(block(ready=False))
    assert phrase.interrupt.is_set() and phrase.triggered
    assert len(phrase.audio) == 16 * 1920
    for _ in range(32):
        phrase.accept(block(0))
    phrase.accept(block())
    assert phrase.finished.is_set() and not phrase.invalid
    assert len(phrase.audio) == (16 + 32) * 1920


def test_never_use_audio_after_realignment_loss_or_truncation():
    for cause in ("epoch", "reference", "microphone", "limit"):
        phrase = duplex.Phrase(Speech(), threading.Event())
        for _ in range(9):
            phrase.accept(block())
        frame = block(epoch=int(cause == "epoch"))
        if cause in {"reference", "microphone"}:
            setattr(frame, cause + "_present", False)
        for _ in range(400 if cause == "limit" else 1):
            phrase.accept(frame)
        assert phrase.finished.is_set() and phrase.invalid


def test_cleaned_wake_hit_during_warmup_never_queues_audio():
    def process(pcm):
        assert len(pcm) == 512
        return 0
    detector = SimpleNamespace(frame_length=512, process=process)
    phrase = duplex.Phrase(Speech(), threading.Event(), detector)
    phrase.accept(block(ready=False))
    phrase.accept(block(ready=False))
    assert phrase.interrupt.is_set()
    assert not phrase.triggered and not phrase.audio


def test_playback_failure_returns_device_to_wake_listener(monkeypatch):
    speaking, interrupt, busy, paused, continuous = (threading.Event() for _ in range(5))
    lock = threading.Lock()
    continuous.set()
    paused.set()
    window = duplex.PlaybackWindow(speaking, interrupt, busy, paused, continuous, lock)
    monkeypatch.setitem(sys.modules, "webrtcvad", SimpleNamespace(Vad=lambda _: Speech()))
    cleaned = []
    monkeypatch.setattr(wake_word, "create_detector",
                        lambda: SimpleNamespace(delete=lambda: cleaned.append("deleted")))
    def failure(*args):
        cleaned.append((busy.is_set(), lock.locked()))
        raise OSError("no render device")
    monkeypatch.setattr(duplex, "_make_capture", failure)
    window.set()
    window.clear()
    assert cleaned == [(True, True), "deleted"]
    assert not lock.locked() and not busy.is_set() and not speaking.is_set()
    assert continuous.is_set() and not interrupt.is_set()
    assert window.audio is None


@pytest.mark.parametrize("phrase,expected", [
    ("open the file", False), ("OPEN, the file!", False), ("", False),
    ("Wait, I meant a different file", True),
])
def test_reject_playback_transcription(phrase, expected):
    assert duplex.distinct_reply(phrase, "Please open the file now.") is expected


def test_wake_worker_defers_open_then_closes_before_handoff(monkeypatch):
    interrupt, speaking, busy, continuous, paused, ready, wake, stop = (
        threading.Event() for _ in range(8)
    )
    order = []
    def read(*a, **kw):
        order.append("read")
        return bytes(1024)
    def opened(**kwargs):
        assert ready.is_set() and not paused.is_set()
        return SimpleNamespace(read=read, close=lambda: order.append("closed"))
    audio = SimpleNamespace(open=opened, terminate=lambda: order.append("terminated"))
    monkeypatch.setitem(sys.modules, "pyaudio", SimpleNamespace(PyAudio=lambda: audio, paInt16=8))
    detector = SimpleNamespace(sample_rate=16000, frame_length=512, process=lambda _: 0,
                               delete=lambda: order.append("deleted"))
    monkeypatch.setattr(wake_word, "create_detector", lambda: detector)
    worker = threading.Thread(target=wake_word.listen, daemon=True, args=(
        interrupt, speaking, busy, continuous, paused, ready, wake, stop))
    worker.start()
    try:
        assert paused.wait(1) and not order
        ready.set()
        assert wake.wait(1) and paused.wait(1)
        assert order == ["read", "closed", "terminated", "deleted"]
    finally:
        stop.set()
        worker.join(1)
    assert not worker.is_alive()


def test_retry_after_device_loss_and_single_hit_during_playback(monkeypatch):
    interrupt, speaking, busy, continuous, paused, ready, wake, stop = (
        threading.Event() for _ in range(8)
    )
    ready.set()
    continuous.set()
    speaking.set()
    attempts = []
    def opened(**kwargs):
        attempts.append("open")
        if len(attempts) == 1:
            raise OSError("unplugged")
        return SimpleNamespace(read=lambda *a, **k: bytes(1024), close=stop.set)
    audio = SimpleNamespace(open=opened, terminate=lambda: None)
    monkeypatch.setitem(sys.modules, "pyaudio", SimpleNamespace(PyAudio=lambda: audio, paInt16=8))
    monkeypatch.setattr(wake_word, "create_detector", lambda: SimpleNamespace(
        frame_length=512, sample_rate=16000, process=lambda _: 0, delete=lambda: None))
    timer = threading.Timer(2, stop.set)
    timer.start()
    try:
        wake_word.listen(interrupt, speaking, busy, continuous, paused, ready, wake, stop)
    finally:
        timer.cancel()
    assert attempts == ["open", "open"] and paused.is_set()
    assert interrupt.is_set() and not wake.is_set()


def test_voice_overrides_persist_and_reset_to_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setenv("JARVIS_TTS_EN_VOICE", "am_michael")
    monkeypatch.setenv("JARVIS_KOKORO_SPEED", "0.92")
    settings_store.update_settings({"voice_en": "bm_daniel", "voice_hi": "hf_alpha",
                                    "voice_speed": "0.96"})
    settings_store.update_settings({"continuous_listening": True})
    assert tts._select_kokoro_voice("hello", "en") == ("b", "bm_daniel")
    assert tts._select_kokoro_voice("नमस्ते", "hi") == ("h", "hf_alpha")
    assert tts._speech_speed() == 0.96
    saved = settings_store.update_settings({
        "voice_en": "../bad", "voice_hi": "no_such_voice", "voice_speed": "nan",
        "vision_screen": "true", "vision_camera": 1,
    })
    assert not saved["vision_screen"] and not saved["vision_camera"]
    assert tts._select_kokoro_voice("hello", "en") == ("a", "am_michael")
    assert tts._speech_speed() == 0.92
