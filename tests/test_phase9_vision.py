"""Use the real command and permission paths without capturing a real desktop."""
import base64
from io import BytesIO
import sys
import threading
from types import SimpleNamespace

import pytest
from PIL import Image

from engine import command, llm_client, settings_store, vision
from engine.automation import executor
from engine.interaction_state import get_interaction_state


@pytest.fixture
def visual(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setenv("JARVIS_AUTOMATION_AUDIT_DB", str(tmp_path / "audit.db"))
    monkeypatch.setenv("OMNIROUTE_VISION_MODEL", "my/visual-model")
    monkeypatch.setenv("OMNIROUTE_API_KEY", "test-only")
    monkeypatch.setattr(llm_client, "llm_client", llm_client.LLMClient())
    monkeypatch.setattr(command, "_assistant_ready", True)
    monkeypatch.setattr(command, "_continuous_listening_event", threading.Event())
    get_interaction_state().clear()
    events = []
    monkeypatch.setattr(command, "speak", lambda text, **kw: events.append(("say", text)))
    monkeypatch.setattr(command, "_safe_display", lambda *args: events.append(args))
    monkeypatch.setattr(command, "takecommand", lambda: "confirm")
    monkeypatch.setattr(command, "record_episode", lambda *a, **k: pytest.fail("stored image turn"))
    monkeypatch.setattr(command.conversation_manager, "add_turn",
                        lambda *a, **k: pytest.fail("stored visual answer"))
    monkeypatch.setattr(command, "build_turn_intelligence_context",
                        lambda *a: pytest.fail("visual request fell through to text chat"))

    def capture(source):
        events.append(("capture", source))
        return Image.new("RGB", (1800, 900), "blue")

    def post(url, **kwargs):
        events.append(("post", kwargs))
        return SimpleNamespace(status_code=200, json=lambda: {
            "choices": [{"message": {"content": "Open Notepad"}}]})

    monkeypatch.setattr(vision, "_capture", capture)
    monkeypatch.setattr(llm_client.requests, "post", post)
    yield events
    get_interaction_state().clear()


@pytest.mark.parametrize("message,expected", [
    ("Read my screen and explain the error", ("screen",)),
    ("What's on my display?", ("screen",)),
    ("Jarvis, look through my webcam. What am I holding?", ("camera",)),
    ("Can you describe the camera?", ("camera",)),
    ("Compare my camera with my screen and check the label", ("screen", "camera")),
    ("Use my screen and my webcam to compare these diagrams", ("screen", "camera")),
    ("Explain the error on my screen", ("screen",)),
    ("What am I holding up to the camera?", ("camera",)),
    ("मेरी स्क्रीन पर क्या है?", ("screen",)),
    ("कैमरे से देखो।", ("camera",)),
    ("How do I read my screen?", ()),
    ("Don't look at my camera", ()),
    ("Open camera", ()),
    ("I read my screen", ()),
    ("read my screenshot file", ()),
])
def test_only_direct_visual_questions(message, expected):
    assert vision.requested_sources(message) == expected


def test_both_sources_require_opt_in_and_single_operation_confirmation(visual):
    settings_store.update_settings({"vision_screen": True, "vision_camera": True})
    command.allCommands("Compare my screen with the camera and explain", voice_input=True)
    messages = [e[1] for e in visual if e[0] == "say"]
    assert "screen and camera" in messages[0] and "OmniRoute" in messages[0]
    assert [e[1] for e in visual if e[0] == "capture"] == ["screen", "camera"]
    posts = [e[1] for e in visual if e[0] == "post"]
    assert len(posts) == 1 and posts[0]["allow_redirects"] is False
    payload = posts[0]["json"]
    assert payload["model"] == "my/visual-model"
    assert "tools" not in payload
    images = [item["image_url"]["url"] for item in payload["messages"][1]["content"]
              if item["type"] == "image_url"]
    assert len(images) == 2
    with Image.open(BytesIO(base64.b64decode(images[0].split(",")[1]))) as img:
        assert img.size == (1600, 800)
        assert img.format == "JPEG"
    assert messages[-1] == "Open Notepad"
    assert not get_interaction_state().has_state()


@pytest.mark.parametrize("block", ["disabled", "partial", "denied", "unauthenticated",
                                   "missing_model", "audit", "revoked"])
def test_blocked_request_never_captures_or_sends(visual, monkeypatch, block):
    settings_store.update_settings({"vision_screen": block != "disabled",
                                    "vision_camera": block != "partial"})
    if block == "denied":
        monkeypatch.setattr(command, "takecommand", lambda: "cancel")
    if block == "unauthenticated":
        monkeypatch.setattr(command, "_assistant_ready", False)
    if block == "missing_model":
        monkeypatch.delenv("OMNIROUTE_VISION_MODEL")
    if block == "audit":
        monkeypatch.setattr(executor, "record_action_event", lambda *a, **kw: False)
    if block == "revoked":
        def revoke():
            settings_store.update_settings({"vision_camera": False})
            return "confirm"
        monkeypatch.setattr(command, "takecommand", revoke)
    command.allCommands("Compare my camera with my screen")
    assert not any(e[0] in {"capture", "post"} for e in visual)
    assert any(e[0] == "receiverText" for e in visual)


def test_vision_failure_has_no_fallback_or_sensitive_exception_text(visual, monkeypatch):
    settings_store.update_settings({"vision_camera": True})
    calls = []
    def broken(*args, **kwargs):
        calls.append(True)
        raise ValueError("private_image_data")
    monkeypatch.setattr(llm_client.requests, "post", broken)
    command.allCommands("Look through my camera")
    assert len(calls) == 1
    assert "private_image_data" not in str(visual)
    assert any(e[0] == "receiverText" and "vision model" in e[1] for e in visual)


def test_camera_released_when_no_frames(monkeypatch):
    released = []
    camera = SimpleNamespace(isOpened=lambda: True, read=lambda: (False, None),
                             release=lambda: released.append(True))
    monkeypatch.setitem(sys.modules, "cv2", SimpleNamespace(VideoCapture=lambda _: camera))
    with pytest.raises(OSError):
        vision._capture("camera")
    assert released == [True]


def test_screen_uses_one_primary_display(monkeypatch):
    from PIL import ImageGrab
    calls = []
    def grab(**kwargs):
        calls.append(kwargs)
        return Image.new("RGB", (32, 32))
    monkeypatch.setattr(ImageGrab, "grab", grab)
    assert vision._image_url("screen").startswith("data:image/jpeg;base64,")
    assert calls == [{"all_screens": False}]
