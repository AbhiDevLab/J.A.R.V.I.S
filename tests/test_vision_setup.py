"""Model discovery and a generated-image check without starting the desktop."""
import base64
from io import BytesIO
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest
import requests
from PIL import Image

from engine import llm_client, vision


def run_listing(monkeypatch, models):
    monkeypatch.setenv("OMNIROUTE_BASE_URL", "http://localhost:20128/v1/")
    monkeypatch.setenv("OMNIROUTE_API_KEY", "test-token")
    monkeypatch.setenv("OMNIROUTE_MODEL", "text-model")
    monkeypatch.setattr(sys, "argv", ["run.py", "--list-models"])
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: pytest.fail("Started a process"))
    monkeypatch.setattr(requests, "post", lambda *a, **kw: pytest.fail("Sent a model request"))

    def fetch(url, **kwargs):
        assert url == "http://localhost:20128/v1/models"
        assert kwargs["headers"]["Authorization"] == "Bearer test-token"
        if models is None:
            raise requests.ConnectionError("test-token")
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"data": models})

    monkeypatch.setattr(requests, "get", fetch)
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py"), run_name="__main__")
    return exit_info.value.code


def test_model_listing_marks_only_advertised_image_inputs(monkeypatch, capsys):
    code = run_listing(monkeypatch, [
        {"id": "mock/one", "architecture": {"input_modalities": ["text", "image"]}},
        {"id": "mock/two", "capabilities": {"vision": True}},
        {"id": "mock/three", "input_modalities": ["image"]},
        {"id": "mock/unknown"}, {"id": "mock/image-maker", "output_modalities": ["image"]},
        {"id": "bad\nid"}, "bad", {},
    ])
    assert code == 0
    output = capsys.readouterr().out
    assert output.count("[image input]") == 3
    assert "mock/one [image input]" in output
    assert "mock/unknown" in output and "mock/image-maker" in output
    assert "test-token" not in output and "bad" not in output


@pytest.mark.parametrize("models", [None, []])
def test_model_listing_offline_or_empty(monkeypatch, capsys, models):
    code = run_listing(monkeypatch, models)
    assert "OmniRoute" in code
    assert "test-token" not in code + capsys.readouterr().out


@pytest.mark.parametrize("reply,expected", [
    ("12345", "VISION OK"), ("wrong-private-output", "did not match"),
    (requests.ConnectionError("private-url"), "reach OmniRoute"),
    (requests.Timeout("private-url"), "timed out"),
    (None, "Set OMNIROUTE_VISION_MODEL"),
])
def test_test_vision_command_uses_only_generated_pixels(monkeypatch, capsys, reply, expected):
    model = "zenmux/z-ai/glm-4.6v-flash-free"
    monkeypatch.setenv("OMNIROUTE_BASE_URL", "http://localhost:20128/v1")
    monkeypatch.setenv("OMNIROUTE_API_KEY", "private-key")
    monkeypatch.setenv("OMNIROUTE_MODEL", "chat")
    monkeypatch.setenv("OMNIROUTE_VISION_MODEL", model if reply is not None else "")
    monkeypatch.setattr(sys, "argv", ["run.py", "--test-vision"])
    monkeypatch.setattr(vision, "get_llm_client", llm_client.LLMClient)
    monkeypatch.setattr(vision, "_capture", lambda *a: pytest.fail("Live image captured"))
    monkeypatch.setattr("random.sample", lambda population, k: list("12345"))
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: pytest.fail("Started process"))
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("Unexpected request"))
    posts = []

    def post(url, **kwargs):
        posts.append((url, kwargs))
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(status_code=200, json=lambda: {
            "choices": [{"message": {"content": reply}}]})

    monkeypatch.setattr(requests, "post", post)
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py"), run_name="__main__")
    output = capsys.readouterr().out
    assert result.value.code == (0 if reply == "12345" else 1)
    assert expected in output and "private" not in output and "base64" not in output
    if reply is None:
        assert not posts
        return
    assert len(posts) == 1
    url, args = posts[0]
    assert url == "http://localhost:20128/v1/chat/completions"
    assert not args["allow_redirects"]
    payload = args["json"]
    assert payload["model"] == model and payload["reasoning"] == {"enabled": False}
    assert payload["max_tokens"] == 2048
    parts = payload["messages"][-1]["content"]
    assert "12345" not in parts[0]["text"]
    with Image.open(BytesIO(base64.b64decode(parts[1]["image_url"]["url"].split(",")[1]))) as img:
        assert img.format == "JPEG" and img.size == (640, 240)
        assert img.getextrema()[0] == (0, 255)
