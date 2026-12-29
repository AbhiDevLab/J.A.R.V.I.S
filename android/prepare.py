"""Fetch the pinned Apache 2.0 model before running Gradle. No user data or API key."""
import hashlib
import os
import shutil
import tempfile
import urllib.request
from pathlib import Path

URL = ("https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/"
       "09816acd5d99df7be770d85ea30822623dab342c/SmolLM2-135M-Instruct-Q4_K_M.gguf")
SHA = "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"
TARGET = Path(__file__).resolve().parent / "app/src/main/assets/local.gguf"


def valid(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == SHA


if __name__ == "__main__":
    if not TARGET.exists() or not valid(TARGET):
        with tempfile.TemporaryDirectory(dir=TARGET.parent) as d:
            part = Path(d) / "download"
            local = os.getenv("JARVIS_MODEL_FILE")
            with (open(local, "rb") if local else urllib.request.urlopen(URL, timeout=180)) as src:
                with part.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
            if not valid(part):
                raise SystemExit("Model verification failed")
            os.replace(part, TARGET)
    print("Verified SmolLM2 weights", SHA)
