"""Launcher lifecycle. Log fixed events only, never the console stream."""
from contextlib import contextmanager
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys


@contextmanager
def desktop_session(directory, safe=False):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    pending = directory / "desktop.running"
    with (directory / "desktop.lock").open("a+b") as lock:
        try:
            if sys.platform == "win32":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("Another desktop instance is already running.") from None
        recovery = pending.exists() or safe
        logger = logging.Logger("desktop")
        sink = RotatingFileHandler(directory / "desktop.log", maxBytes=128_000,
                                   backupCount=3, encoding="utf-8")
        sink.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(sink)
        try:
            pending.touch()
            logger.info("starting recovery=%s", recovery)
            yield recovery, logger
        except BaseException:
            logger.error("interrupted exit, recovery scheduled")
            raise
        else:
            pending.unlink(missing_ok=True)
            logger.info("clean exit")
        finally:
            sink.close()


def supervise(mp, start, listen, safe, log):
    interrupt, speaking, busy, continuous, paused, ready, wake, shutdown = (
        mp.Event() for _ in range(8)
    )
    events = interrupt, speaking, busy, continuous, paused, ready, wake
    if safe:
        paused.set()
        print("Recovery mode: automatic listening and device setup are paused. "
              "Sign in normally. Close cleanly to resume on the next start.")
    ui = mp.Process(target=start, args=events, name="JARVIS-Desktop")
    listener = None
    ui.start()
    try:
        if not safe:
            listener = mp.Process(target=listen, args=(*events, shutdown), name="JARVIS-Wake")
            listener.start()
        ui.join()
        if ui.exitcode:
            log.error("desktop exited with code %d", ui.exitcode)
            raise SystemExit(ui.exitcode)
    finally:
        shutdown.set()
        if listener is not None and listener.pid is not None:
            listener.join(timeout=3)
            if listener.is_alive():
                listener.terminate()
                listener.join()
        if ui.is_alive():
            ui.terminate()
            ui.join()
