"""Packaging and recovery tests. The managed installer directory is always disposable."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import zipfile

import pytest

from engine import desktop_runtime, settings_store
from tools import build_desktop, install_desktop


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    dest = tmp_path_factory.mktemp("package")
    first = build_desktop.build(dest)
    second = build_desktop.build(dest / "second")
    assert first.read_bytes() == second.read_bytes()
    assert first.with_suffix(".zip.sha256").read_text().startswith(sha256(first.read_bytes()).hexdigest())
    return first


@pytest.fixture
def unpacked(tmp_path, package):
    dest = tmp_path / "source"
    with zipfile.ZipFile(package) as archive:
        archive.extractall(dest)
    return dest


def test_verifiable_distribution_without_machine_state(unpacked):
    manifest, files = install_desktop.verify(unpacked)
    assert manifest["version"] == build_desktop.VERSION
    assert {"engine/providers.py", "www/connections.js", "www/assets/audio/start_sound.mp3",
            "engine/auth/trainer.py", "engine/auth/capture_samples.py"} <= files.keys()
    for name in files:
        assert not name.startswith(("data/", "envjarvis/", "android/", "tests/",
                                    "engine/auth/samples/", "engine/auth/trainer/"))
        assert not name.endswith((".db", ".sqlite3", ".env", ".pkl", ".log", ".pyc"))
    subprocess.run([sys.executable, "-I", str(unpacked / "setup.py"), "--verify-only"], check=True)


@pytest.mark.parametrize("name", ["data/settings.json", "engine/auth/trainer/embeddings.pkl",
                                  "engine/auth/samples/owner.jpg", ".env", "engine/../prefs",
                                  r"engine\..\user", "Android/app", "/tmp/file", "www/prefs:stream"])
def test_reject_unsafe_package_paths(unpacked, name):
    file = unpacked / "manifest.json"
    doc = json.loads(file.read_bytes())
    doc["files"][name] = "x"
    file.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="Unexpected package"):
        install_desktop.verify(unpacked)


def test_modified_payload_rejected_before_provisioning(tmp_path, unpacked):
    (unpacked / "payload/run.py").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Damaged"):
        install_desktop.install(unpacked, tmp_path/"target", lambda *_: pytest.fail("Unexpected install"))


def test_install_upgrade_and_runtime_failure_preserve_user_data(tmp_path, unpacked):
    target = tmp_path / "windows user" / "app"
    def provision(runtime, lock):
        assert "pywin32==" in lock.read_text()
        (runtime / "python.marker").touch()
    def fail(runtime, lock):
        raise RuntimeError("Dependency failure")
    with pytest.raises(RuntimeError):
        install_desktop.install(unpacked, target, fail)
    assert not list(target.iterdir())
    launcher = install_desktop.install(unpacked, target, provision)
    previous = launcher.read_bytes()
    for filename in (".env", "jarvis.db", "data/settings.json", "data/providers/chat.bin",
                     "data/jarvis_memory.db", "engine/auth/trainer/embeddings.pkl"):
        path = target / filename
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b"private state")
    with pytest.raises(RuntimeError):
        install_desktop.install(unpacked, target, fail)
    assert previous == launcher.read_bytes()
    install_desktop.install(unpacked, target, provision)
    assert previous != launcher.read_bytes()
    assert len([f for f in target.rglob("*") if f.is_file() and f.read_bytes() == b"private state"]) == 6
    assert "Enroll.cmd" in launcher.read_text()
    assert "Owner --id 1" in (target / "Enroll.cmd").read_text()
    (target / "data/desktop.running").touch()
    with pytest.raises(ValueError, match="Close JARVIS"):
        install_desktop.install(unpacked, target, provision)


def test_foreign_directory_rejected(tmp_path, unpacked):
    with pytest.raises(ValueError, match="unmanaged"):
        install_desktop.install(unpacked, tmp_path, lambda *_: pytest.fail("Unexpected install"))


def test_locked_file_rolls_back_previous_replacements(tmp_path, monkeypatch):
    (tmp_path / "old").write_bytes(b"old")
    swap = install_desktop.os.replace
    def blocked(src, dest):
        if dest.name == "locked":
            raise PermissionError
        swap(src, dest)
    monkeypatch.setattr(install_desktop.os, "replace", blocked)
    with pytest.raises(PermissionError):
        install_desktop.activate(tmp_path, {"old":b"replacement", "new":b"x", "locked":b"x"})
    assert (tmp_path / "old").read_bytes() == b"old"
    assert not (tmp_path / "new").exists()


def test_single_instance_and_crash_recovery(tmp_path):
    with pytest.raises(RuntimeError):
        with desktop_runtime.desktop_session(tmp_path) as (safe, _):
            assert not safe
            with pytest.raises(SystemExit, match="already running"):
                with desktop_runtime.desktop_session(tmp_path):
                    pytest.fail("Second launch")
            raise RuntimeError("private-secret")
    with desktop_runtime.desktop_session(tmp_path) as (safe, _):
        assert safe
    with desktop_runtime.desktop_session(tmp_path) as (safe, _):
        assert not safe
    assert not (tmp_path / "desktop.running").exists()
    log = (tmp_path / "desktop.log").read_text()
    assert "private-secret" not in log and "recovery scheduled" in log


@pytest.mark.parametrize("safe,exitcode", [(True, 0), (False, 0), (False, 1)])
def test_shutdown_stops_wake_and_never_replays_commands(tmp_path, safe, exitcode):
    import threading
    workers = []
    class Worker:
        def __init__(self, *, target, args, name):
            self.pid, self.exitcode, self.running = 1, exitcode, False
            self.name, self.events = name, args
            workers.append(self)
        def start(self):
            self.running = True
        def join(self, timeout=None):
            if timeout is None:
                self.running = False
        def is_alive(self):
            return self.running
        def terminate(self):
            self.running = False
    mp = SimpleNamespace(Event=threading.Event, Process=Worker)
    def launch():
        with desktop_runtime.desktop_session(tmp_path, safe) as (recovery, log):
            desktop_runtime.supervise(mp, None, None, recovery, log)
    if exitcode:
        with pytest.raises(SystemExit):
            launch()
    else:
        launch()
    assert len(workers) == (1 if safe else 2)
    assert all(not w.running for w in workers)
    if safe:
        assert workers[0].events[4].is_set()
    else:
        assert workers[1].events[-1].is_set()
    assert (tmp_path / "desktop.running").exists() == bool(exitcode)


def test_preference_write_failure_is_atomic(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", tmp_path / "settings.json")
    old = settings_store.save_settings({"vision_screen":False})
    def locked(*args):
        raise PermissionError
    monkeypatch.setattr(settings_store.os, "replace", locked)
    with pytest.raises(PermissionError):
        settings_store.update_settings({"vision_screen":True})
    assert settings_store.load_settings(strict=True) == old
    assert len(list(tmp_path.iterdir())) == 1
