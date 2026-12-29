"""Verify the delivered signed Android package against the checked-out HUD and model."""
import hashlib
import os
import struct
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import prepare


def verify(path):
    tools = Path(os.environ["ANDROID_HOME"]) / "build-tools/35.0.0"
    subprocess.run([tools / ("apksigner.bat" if os.name == "nt" else "apksigner"), "verify", path], check=True)
    subprocess.run([tools / ("zipalign.exe" if os.name == "nt" else "zipalign"),
                    "-c", "-P", "16", "4", path], check=True)
    with ZipFile(path) as apk:
        if apk.testzip() is not None:
            raise ValueError("Corrupt APK")
        for name in apk.namelist():
            if name.endswith((".pem", ".jks", ".env", ".key", ".sqlite", ".keystore", "jarvis-pair.json")):
                raise ValueError("Unexpected private material in package")
        assets = ROOT / "app/src/main/assets"
        for source in assets.rglob("*"):
            if source.is_file() and source.suffix != ".gguf":
                if apk.read("assets/" + source.relative_to(assets).as_posix()) != source.read_bytes():
                    raise ValueError(f"Stale asset {source.name}")
        with apk.open("assets/local.gguf") as model:
            if hashlib.file_digest(model, "sha256").hexdigest() != prepare.SHA:
                raise ValueError("Unexpected model")
        for abi, arch in [("arm64-v8a", 183), ("x86_64", 62)]:
            library = apk.read("lib/" + abi + "/libjarvis.so")
            if library[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H",library,18)[0] != arch:
                raise ValueError("Unexpected ELF target")
            phoff = struct.unpack_from("<Q",library,32)[0]
            size,count = struct.unpack_from("<HH",library,54)
            segments = [struct.unpack_from("<II6Q",library,phoff+size*i) for i in range(count)]
            alignments = [row[-1] for row in segments if row[0] == 1]
            if not alignments or min(alignments) < 16384:
                raise ValueError("Check ELF page alignment for " + abi)
            print(abi, "verified")
    with path.open("rb") as f:
        print(hashlib.file_digest(f, "sha256").hexdigest(), path.name)


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/standalone/JARVIS-Android-Preview.apk")
