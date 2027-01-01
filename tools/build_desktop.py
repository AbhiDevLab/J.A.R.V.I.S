"""Build the Windows per-user installer ZIP from the staged desktop snapshot."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0-rc1"
NAME = f"JARVIS-Desktop-{VERSION}-Windows-x64.zip"
STATIC = {"run.py", "main.py", "requirements-windows.lock", ".env.example",
          "www/assets/audio/start_sound.mp3", "www/assets/images/jarvis_icon.ico",
          "docs/desktop-connections.md", "docs/phase-9-windows.md", "docs/phase-9.2-voice-interaction.md",
          "docs/phase-11-hud.jpg", "docs/phase-11-ui.md", "docs/desktop-briefings.md", "requirements-aec-probe.txt"}
SETUP = b"""@echo off
setlocal
cd /d "%~dp0"
py -3.11 -I setup.py
if errorlevel 1 (
 echo Setup did not finish. Check for 64-bit Python 3.11 and read the error above.
 pause
 exit /b 1
)
pause
"""


def runtime_file(name):
    path = Path(name)
    if name in STATIC:
        return True
    if path.parent.as_posix() in {"engine", "engine/auth", "engine/automation"}:
        return path.suffix == ".py" and name != "engine/db.py"
    if path.parent.as_posix() == "www":
        return path.suffix in {".js", ".html", ".css"}
    return path.parent.as_posix() == "www/assets/vendor" and path.suffix in {".js", ".md", ".txt"}


def build(destination):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)
    names = git("ls-files", "-z").decode().strip("\0").split("\0")
    files = {}
    for name in sorted(filter(runtime_file, names)):
        # Use index bytes even on a Windows checkout with automatic CRLF conversion.
        if not git("ls-files", "-s", "--", name).startswith(b"100"):
            raise ValueError(f"Only regular files are allowed: {name}")
        files[name] = git("show", ":" + name)
        if name.endswith(".py"):
            compile(files[name], name, "exec")
    required = STATIC | {"engine/providers.py", "engine/auth/trainer.py",
                         "engine/auth/capture_samples.py", "www/index.html", "www/connections.js"}
    if missing := required - files.keys():
        raise ValueError(f"Missing desktop files: {sorted(missing)}")
    entries = {"payload/" + name: data for name, data in files.items()}
    manifest = {"version": VERSION, "files": {k: sha256(v).hexdigest() for k, v in files.items()}}
    entries["manifest.json"] = json.dumps(manifest, indent=2, sort_keys=True).encode()
    entries["Install.cmd"] = SETUP.replace(b"\n", b"\r\n")
    entries["setup.py"] = git("show", ":tools/install_desktop.py")
    entries["START-HERE.md"] = git("show", ":docs/desktop-release.md")
    destination.mkdir(parents=True, exist_ok=True)
    output = destination / NAME
    with zipfile.ZipFile(output, "w") as package:
        for path, data in sorted(entries.items()):
            info = zipfile.ZipInfo(path, (2027, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            package.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    digest = sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256").write_text(f"{digest}  {NAME}\n", encoding="ascii")
    return output


if __name__ == "__main__":
    print(build(ROOT / "dist"))
