"""Windows user installer. Run from the extracted and verified release archive."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import venv

MARKER = ".jarvis-install.json"
ROOT = Path(__file__).resolve().parent


def verify(source):
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(-rc[0-9]+)?", manifest["version"]):
        raise ValueError("Invalid package version")
    files = {}
    for name, expected in manifest["files"].items():
        path = PurePosixPath(name)
        if (not re.fullmatch(r"[.\w/-]+", name) or path.is_absolute() or str(path) != name
                or ".." in path.parts or path.parts[0] not in
                {"engine", "www", "docs", "run.py", "main.py", ".env.example",
                 "requirements-windows.lock", "requirements-aec-probe.txt"}
                or path.parts[:3] in (("engine", "auth", "trainer"), ("engine", "auth", "samples"))):
            raise ValueError("Unexpected package path")
        file = source / "payload" / path
        if not file.resolve().is_relative_to((source / "payload").resolve()):
            raise ValueError("Package path escaped its directory")
        content = file.read_bytes()
        if sha256(content).hexdigest() != expected:
            raise ValueError("Damaged file: " + name)
        files[name] = content
    if not {"main.py", "run.py", "www/index.html", ".env.example",
            "requirements-windows.lock"}.issubset(files):
        raise ValueError("Incomplete release")
    return manifest, files


def provision(runtime, lock):
    print("Creating an isolated Python 3.11 environment. Downloads can take several minutes.")
    venv.create(runtime, with_pip=True)
    python = str(runtime / "Scripts" / "python.exe")
    def run(*args):
        subprocess.run([python, "-I", *args], check=True)
    run("-m", "pip", "install", "--disable-pip-version-check", "--prefer-binary", "-r", str(lock))
    run("-m", "pip", "check")
    run("-c", "import torch, torchvision, cv2, pvporcupine, pyaudio, eel, win32crypt, transformers;"
        "from kokoro import KPipeline; from facenet_pytorch import InceptionResnetV1;"
        "assert transformers.is_torch_available();"
        "b = win32crypt.CryptProtectData(b'check','JARVIS',None,None,None,1);"
        "assert win32crypt.CryptUnprotectData(b,None,None,None,1)[1] == b'check'")


def launchers(runtime):
    python = f'"%~dp0{runtime}\\Scripts\\python.exe"'
    prefix = '@echo off\nsetlocal\ncd /d "%~dp0"\nset PYTHONUTF8=1\n'
    enroll = '''if exist "engine\\auth\\trainer\\embeddings.pkl" (
 echo You already have a face profile. This command will not overwrite it.
 pause
 exit /b 1
)
echo Capture will use the webcam and save face samples privately in this installation.
choice /m "Begin enrollment"
if errorlevel 2 exit /b 1
''' + python + r''' engine\auth\capture_samples.py --label Owner --id 1 --count 50
if errorlevel 1 goto failed
''' + python + r''' engine\auth\trainer.py
if errorlevel 1 goto failed
echo Enrollment complete. Launch JARVIS.cmd to sign in.
pause
exit /b 0
:failed
echo Face enrollment did not finish. Check your camera and the model downloads.
pause
exit /b 1
'''
    launch = '''if not exist "engine\\auth\\trainer\\embeddings.pkl" (
 echo Run Enroll.cmd first if you have not configured your own voice fallback.
)
''' + python + ' run.py %*\nif errorlevel 1 pause\n'
    return {name:(prefix + content).replace("\n", "\r\n").encode("ascii")
            for name, content in (("Enroll.cmd", enroll), ("JARVIS.cmd", launch))}


def activate(target, files):
    # Each new file is installed by atomic replacement on the target filesystem.
    # Keep originals for rollback if any subsequent file is locked or unwritable.
    with tempfile.TemporaryDirectory(dir=target) as backup:
        old = {}
        try:
            for name, data in files.items():
                dest = target / name
                if not dest.resolve().is_relative_to(target.resolve()):
                    raise ValueError("Installation path escaped its directory")
                dest.parent.mkdir(parents=True, exist_ok=True)
                previous = None
                if dest.exists():
                    previous = Path(backup) / str(len(old))
                    shutil.copy2(dest, previous)
                staged = Path(backup) / "new"
                staged.write_bytes(data)
                os.replace(staged, dest)
                old[dest] = previous
        except BaseException:
            for dest, previous in reversed(list(old.items())):
                if previous is None:
                    dest.unlink(missing_ok=True)
                else:
                    os.replace(previous, dest)
            raise


def install(source, target, setup=provision):
    manifest, files = verify(source)
    target.mkdir(parents=True, exist_ok=True)
    if any(target.iterdir()) and not (target / MARKER).is_file():
        raise ValueError("Destination contains unmanaged files. Leave them intact and choose a clean installation.")
    if (target / "data" / "desktop.running").exists():
        raise ValueError("Close JARVIS cleanly before updating. After a crash, start and close recovery mode first.")
    # Venv launchers embed absolute paths. Build at a permanent path, then swap
    # the app and launchers together. Never reinstall over a working runtime.
    runtime = Path(tempfile.mkdtemp(prefix="runtime-", dir=target))
    try:
        setup(runtime, source / "payload" / "requirements-windows.lock")
        files.update(launchers(runtime.name))
        if not (target / ".env").exists():
            files[".env"] = files[".env.example"]
        files[MARKER] = json.dumps({"version": manifest["version"], "runtime": runtime.name}).encode()
        activate(target, files)
    except BaseException:
        shutil.rmtree(runtime, ignore_errors=True)
        raise
    return target / "JARVIS.cmd"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.verify_only:
        manifest, files = verify(ROOT)
        print("Verified", manifest["version"], len(files), "files")
        return
    if (sys.platform != "win32" or sys.version_info[:2] != (3, 11)
            or sys.maxsize <= 2**32 or platform.machine().lower() not in {"amd64", "x86_64"}):
        sys.exit("Setup requires Windows x64 and 64-bit Python 3.11.")
    target = Path(os.environ["LOCALAPPDATA"]) / "AbhiDevLab" / "JARVIS"
    launcher = install(ROOT, target)
    print("Installed:", launcher)
    print("For first sign-in, run Enroll.cmd in the folder that opens, then run JARVIS.cmd.")
    os.startfile(str(target))


if __name__ == "__main__":
    main()
