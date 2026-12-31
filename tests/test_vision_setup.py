"""Model discovery must work without launching JARVIS or sending a screenshot."""
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest
import requests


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
