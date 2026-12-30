"""One desktop presentation per authenticated JARVIS session."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import eel

from engine import briefings
from engine.briefing_sources import preview


class Playback:
    """Preserve the hotword/duplex events while reporting actual playback start."""

    def __init__(self, signal, started):
        self.signal = signal
        self.started = started

    def set(self):
        if self.signal is not None:
            self.signal.set()
        self.started()

    def clear(self):
        if self.signal is not None:
            self.signal.clear()


class Interrupt:
    """A Stop click during synthesis must survive the normal playback reset."""

    def __init__(self, signal, stopped):
        self.signal = signal
        self.stopped = stopped

    def is_set(self):
        return self.stopped.is_set() or (self.signal is not None and self.signal.is_set())

    def clear(self):
        if self.signal is not None:
            self.signal.clear()


_fetch = ThreadPoolExecutor(max_workers=3, thread_name_prefix="briefing")
_images = ThreadPoolExecutor(max_workers=4, thread_name_prefix="briefing-image")


def _wait(future, cancelled=None, on_tick=None):
    # Let Eel process Stop, close and preview calls during network I/O and TTS.
    while not future.done():
        if cancelled and cancelled.is_set():
            future.cancel()
            return None
        if on_tick:
            on_tick()
        if threading.current_thread() is threading.main_thread():
            eel.sleep(0.025)
        elif cancelled:
            cancelled.wait(0.025)
        else:
            return future.result()
    return future.result()


class Presentation:
    def __init__(self):
        self.active = None

    def clear(self):
        old, self.active = self.active, None
        if old:
            old.cancel.set()
            old.silence.set()

    def control(self, uid, close):
        current = self.active
        if not current or current.uid != uid:
            return False
        if close:
            self.clear()
        else:
            current.silence.set()
        return True

    def capture_reply(self, capture):
        # Keep the command lock until the existing bounded microphone call has
        # relinquished its device. Closing the board must discard late words.
        current = self.active
        if threading.current_thread() is threading.main_thread():
            reply = _wait(_fetch.submit(capture, True, "en"))
        else:
            reply = capture(True, "en")
        if current is not self.active or (current and current.silence.is_set()):
            return None
        return reply

    def image(self, uid, slot):
        current = self.active
        if not current or current.uid != uid or not current.board or type(slot) is not int:
            return ""
        page = next((p for p in current.board.pages if p.get("slot") == slot), None)
        if not page or slot in current.requested:
            return ""
        current.requested.add(slot)
        try:
            result = _wait(_images.submit(preview, page["thumb"], current.cancel), current.cancel)
            return result if self.active is current and result else ""
        except (OSError, ValueError, KeyError, SyntaxError, RuntimeError):
            return ""

    def run(self, request, display, speak, read, continuous):
        previous = self.active.board if self.active else None
        self.clear()
        current = self.active = briefings.Session()
        uid = current.uid
        display("beginBriefing", uid, request.topic or (previous.subject if previous else ""))
        try:
            board = _wait(
                _fetch.submit(briefings.fetch, request, previous, current.cancel), current.cancel
            )
            if self.active is not current:
                return "cancelled"
            if not board:
                self.clear()
                problem = "No matching previews" if request.kind == "images" else "No matching article"
                display(
                    "finishBriefing",
                    uid,
                    problem + ". Check your connection or try a more specific topic.",
                )
                return "failed"
            current.board = board
            display("showBriefing", uid, board.payload(), read)
            if not read:
                return "success"
            for index, line in briefings.narration(board):
                if current.silence.is_set():
                    return "cancelled"
                interrupted = _read_line(current, index, line, display, speak, continuous)
                if current.silence.is_set():
                    return "cancelled"
                if interrupted:
                    return "interrupted"
            return "success"
        finally:
            if self.active is current:
                display("finishBriefing", uid, "")


def _read_line(session, index, line, display, speak, continuous):
    # The continuous listener owns its duplex playback window. Manual commands
    # must keep Eel responsive to close and stop events while speech runs.
    def audible():
        if not session.silence.is_set():
            display("focusBriefing", session.uid, index)

    def play(on_start):
        return speak(
            line,
            display=False,
            language="en",
            respect_voice_setting=True,
            briefing_stop=session.silence,
            briefing_started=on_start,
        )

    if continuous:
        return play(audible)
    started = threading.Event()

    def tick():
        if started.is_set():
            started.clear()
            audible()

    # Release the command lock only after the device has finished playing.
    interrupted = _wait(_fetch.submit(play, started.set), on_tick=tick)
    tick()
    return interrupted
