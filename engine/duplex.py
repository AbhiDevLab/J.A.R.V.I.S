"""Optional Windows full-duplex playback window, isolated from normal STT.

Echoff owns both endpoints. Retain only a bounded, echo-reduced phrase in
RAM. No audio is recorded to disk or handed to the Google STT fallback.
"""
from __future__ import annotations

from collections import deque
from difflib import SequenceMatcher
import math
import os
import re
import struct
import threading
import time


def enabled():
    return (os.name == "nt"
            and os.getenv("JARVIS_AEC_HARDWARE_VERIFIED") == "1"
            and os.getenv("JARVIS_SPEECH_BARGE_IN") == "1")


def distinct_reply(text, spoken):
    """Discard obvious play-through, including punctuation-only differences."""
    def words(value):
        return " ".join(re.findall(r"[\w\u0900-\u097f]+", value.casefold()))
    reply, output = words(text), words(spoken)
    if not reply or reply in output:
        return False
    return SequenceMatcher(None, reply, output).ratio() < 0.82


class Phrase:
    """Endpoint a single utterance from matched 20 ms, 48 kHz mono blocks."""

    def __init__(self, vad, interrupt, wake_detector=None):
        self.vad = vad
        self.interrupt = interrupt
        self.wake_detector = wake_detector
        self.wake_samples = []
        self.preroll = deque(maxlen=16)
        self.votes = deque(maxlen=10)
        self.audio = bytearray()
        self.epoch = None
        self.armed = self.silence = 0
        self.triggered = False
        self.finished = threading.Event()
        self.invalid = False

    def _wake_word(self, samples):
        # Keep "Jarvis" usable while the AEC filter warms up. Feed the
        # detector from the same cleaned stream, never a second microphone.
        detector = self.wake_detector
        if detector is None:
            return False
        self.wake_samples.extend(
            (a + b + c) // 3 for a, b, c in zip(samples[::3], samples[1::3], samples[2::3])
        )
        while len(self.wake_samples) >= detector.frame_length:
            block = self.wake_samples[:detector.frame_length]
            del self.wake_samples[:detector.frame_length]
            if detector.process(block) >= 0:
                return True
        return False

    def accept(self, frame):
        if self.finished.is_set():
            return
        epoch = (frame.state.alignment_epoch, frame.state.echo_path_reset_count)
        if (not frame.microphone_present or not frame.reference_present
                or len(frame.microphone_clean) != 960
                or (self.epoch is not None and self.epoch != epoch)):
            self.invalid = True
            self.finished.set()
            return
        self.epoch = epoch
        samples = [max(-32768, min(32767, round(x * 32768))) for x in frame.microphone_clean]
        pcm = struct.pack("<960h", *samples)
        rms = math.sqrt(sum(x * x for x in samples) / 960)
        voice = self.vad.is_speech(pcm, 48000) and rms > 200

        if not self.triggered:
            if self._wake_word(samples):
                self.finished.set()
                self.interrupt.set()
                return
            # A near-end voice can briefly lower the rolling suppression score.
            # Give speech onset 300 ms after the last verified quality window.
            ready = frame.state.echo_path_ready and frame.state.echo_path_quality_ready
            self.armed = 15 if ready else max(0, self.armed - 1)
            if not self.armed:
                self.preroll.clear()
                self.votes.clear()
                return
            self.preroll.append(pcm)
            self.votes.append(voice)
            if sum(self.votes) >= 8:
                self.triggered = True
                self.audio.extend(b"".join(self.preroll))
                self.interrupt.set()
            return

        self.audio.extend(pcm)
        self.silence = 0 if voice else self.silence + 1
        if self.silence >= 32:
            self.finished.set()
        elif len(self.audio) >= 48000 * 2 * 8:
            # Never execute a truncated phrase.
            self.invalid = True
            self.finished.set()


def _make_capture(on_frame):
    import echoff

    if echoff.__version__ != "0.3.0":
        raise RuntimeError("Unverified Echoff version")
    return echoff.AecCapture(
        echoff.AecConfig(echo_path_warmup_s=1.0, startup_timeout_s=2.0),
        on_frame=on_frame, output_dir=None, console_diagnostics=False,
        microphone_device=os.getenv("JARVIS_AEC_MICROPHONE") or None,
        reference_device=os.getenv("JARVIS_AEC_OUTPUT") or None,
    )


class PlaybackWindow:
    """Speaking-event adapter. The TTS player brackets actual playback with set/clear."""

    def __init__(self, speaking, interrupt, busy, paused, continuous, mic_lock):
        self.speaking = speaking
        self.interrupt = interrupt
        self.busy = busy
        self.paused = paused
        self.continuous = continuous
        self.lock = mic_lock
        self.worker = None
        self.done = threading.Event()
        self.audio = None

    def set(self):
        if self.worker is not None or not self.lock.acquire(blocking=False):
            self.speaking.set()
            return
        self.busy.set()
        try:
            if not self.paused.wait(0.5) or not self.continuous.is_set():
                self._release()
            else:
                self.worker = threading.Thread(target=self._monitor, daemon=True,
                                               name="jarvis-aec-playback")
                self.worker.start()
        except Exception:
            self.worker = None
            self._release()
        self.speaking.set()

    def _release(self):
        self.busy.clear()
        self.lock.release()

    def clear(self):
        self.speaking.clear()
        self.done.set()
        if self.worker is not None:
            # Wait for one bounded phrase, never reopen STT over a live capture.
            self.worker.join(timeout=11)
            if self.worker.is_alive():
                self.audio = None
                self.continuous.clear()
                print("Audio shutdown timed out. Continuous listening paused.")

    def _monitor(self):
        detector = None
        try:
            import webrtcvad
            from engine.wake_word import create_detector

            detector = create_detector()
            phrase = Phrase(webrtcvad.Vad(2), self.interrupt, detector)
            with _make_capture(phrase.accept) as capture:
                deadline = None
                while self.continuous.is_set() and not phrase.finished.wait(0.025):
                    capture.raise_if_failed()
                    if self.done.is_set():
                        if not phrase.triggered:
                            return
                        if deadline is None:
                            deadline = time.monotonic() + 8.5
                        if time.monotonic() >= deadline:
                            return
                if not self.continuous.is_set() or phrase.invalid:
                    return
                capture.raise_if_failed()
            if phrase.triggered and phrase.finished.is_set() and not phrase.invalid:
                self.audio = bytes(phrase.audio)
        except Exception as exc:
            print(f"Speech interruption unavailable ({type(exc).__name__}). Using wake word.")
        finally:
            try:
                if detector is not None:
                    detector.delete()
            finally:
                self._release()

    def reply(self, spoken):
        """Use local Whisper only. Never turn an echoed assistant reply into a command."""
        if not self.audio or not self.continuous.is_set():
            return None
        from speech_recognition import AudioData
        from engine.stt import _transcribe_local, _env_flag

        pcm, self.audio = self.audio, None
        if not _env_flag("JARVIS_STT_ENABLED", True):
            return None
        try:
            text, language, _ = _transcribe_local(AudioData(pcm, 48000, 2))
            if (language in {"en", "hi"} and distinct_reply(text, spoken)
                    and self.continuous.is_set()):
                return text.strip(), language, True
        except Exception as exc:
            print(f"Interrupted phrase could not be decoded ({type(exc).__name__}).")
        return None
