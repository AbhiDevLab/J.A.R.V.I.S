"""Porcupine 1.9.5 worker. One device owner and at most one outstanding wake."""
from __future__ import annotations

import os
import struct
import time
from contextlib import ExitStack


def should_pause_hotword(continuous_mode, mic_busy, speaking):
    return bool(mic_busy) or (bool(continuous_mode) and not bool(speaking))


def route_hotword_activation(continuous_mode, speaking, interrupt_event):
    if speaking:
        if interrupt_event is not None:
            interrupt_event.set()
        return "interrupted"
    return "ignored" if continuous_mode else "activate"


def sensitivity():
    try:
        level = float(os.getenv("JARVIS_WAKE_SENSITIVITY", "0.55"))
    except ValueError:
        return 0.55
    return level if 0.1 <= level <= 0.95 else 0.55


def create_detector():
    import pvporcupine

    return pvporcupine.create(keywords=["jarvis"], sensitivities=[sensitivity()])


def listen(interrupt, speaking, busy, continuous, paused, ready, wake, shutdown):
    """Acknowledge release only after closing the stream, including on failures."""
    def available():
        return (ready.is_set() and not shutdown.is_set()
                and not (wake.is_set() and not speaking.is_set())
                and not should_pause_hotword(continuous.is_set(), busy.is_set(), speaking.is_set()))

    delay = 0.25
    next_hit = 0.0
    paused.set()
    while not shutdown.is_set():
        if not available():
            shutdown.wait(0.035)
            continue
        paused.clear()
        try:
            # Recheck after withdrawing the acknowledgement and before opening.
            if not available():
                continue
            import pyaudio

            with ExitStack() as cleanup:
                detector = create_detector()
                cleanup.callback(detector.delete)
                audio = pyaudio.PyAudio()
                cleanup.callback(audio.terminate)
                if not available():
                    continue
                stream = audio.open(
                    format=pyaudio.paInt16, channels=1, rate=detector.sample_rate,
                    input=True, frames_per_buffer=detector.frame_length,
                )
                cleanup.callback(stream.close)
                layout = struct.Struct(f"<{detector.frame_length}h")
                while available():
                    playing = speaking.is_set()
                    data = stream.read(detector.frame_length, exception_on_overflow=False)
                    if not available() or playing != speaking.is_set():
                        continue
                    hit = detector.process(layout.unpack(data))
                    now = time.monotonic()
                    if hit < 0 or now < next_hit:
                        continue
                    next_hit = now + 1.25
                    decision = route_hotword_activation(continuous.is_set(), playing, interrupt)
                    if decision == "activate":
                        wake.set()
                    if decision == "interrupted":
                        # A second detection of the same word must not start a new turn.
                        break
            delay = 0.25
        except Exception as exc:
            print(f"Wake-word input unavailable ({type(exc).__name__}). Retrying in {delay:g}s.")
            paused.set()
            shutdown.wait(delay)
            delay = min(delay * 2, 8.0)
        finally:
            paused.set()
