"""Verify a release on Windows using a disposable folder and dummy credentials.

This downloads the pinned runtime. It never opens the dashboard, asks the
provider to run inference or uses the camera, speaker, screen or microphone.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from build_desktop import build


def check():
    if sys.platform != "win32" or sys.version_info[:2] != (3, 11) or sys.maxsize <= 2**32:
        raise SystemExit("Run with Windows x64 Python 3.11.")
    with tempfile.TemporaryDirectory(prefix="jarvis-check-") as folder:
        root = Path(folder)
        source = root / "unpacked"
        with zipfile.ZipFile(build(root)) as package:
            package.extractall(source)

        def run(python, cwd, *args):
            subprocess.run([str(python), *args], cwd=cwd, check=True, env={
                **os.environ, "PYTHONUTF8": "1", "PYTHONPATH": "", "PYTHONNOUSERSITE": "1",
            })

        run(sys.executable, source, "-I", "setup.py", "--verify-only")
        run(sys.executable, source, "-c",
            "from pathlib import Path; from setup import install; "
            "install(Path.cwd(), Path.cwd().parent / 'Desktop App')")
        app = root / "Desktop App"
        metadata = json.loads((app / ".jarvis-install.json").read_bytes())
        python = app / metadata["runtime"] / "Scripts" / "python.exe"
        run(python, app, "run.py", "--help")
        run(python, app, "-c", """
from engine import providers
import main
p = providers.Profile('custom', 'http://127.0.0.1:9876/v1', 'fixture', 'dummy-profile-token')
providers.save('vision', p)
assert b'dummy-profile-token' not in (providers.STORE / 'vision.bin').read_bytes()
assert not providers.active('chat').saved
""")
        run(python, app, "-c", """
from engine import providers
from engine.desktop_runtime import desktop_session
p = providers.active('vision')
assert p.saved and p.model == 'fixture' and p.key == 'dummy-profile-token'
assert 'key' not in p.public()
providers.reset('vision')
assert not providers.active('vision').saved
with desktop_session('data') as (safe, log):
    assert not safe
""")
        print("Verified Windows setup, app imports, DPAPI across processes and clean shutdown.")


if __name__ == "__main__":
    check()
