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
    assert "reasoning" not in payload and payload["max_tokens"] == 650
    assert "tools" not in payload
    images = [item["image_url"]["url"] for item in payload["messages"][1]["content"]
              if item["type"] == "image_url"]
    assert len(images) == 2
    with Image.open(BytesIO(base64.b64decode(images[0].split(",")[1]))) as img:
        assert img.size == (1600, 800)
        assert img.format == "JPEG"
    assert messages[-1] == "Open Notepad"
    assert not get_interaction_state().has_state()


@pytest.mark.parametrize("reply", [
    "Confirmed.", ("Yes, I confirm!", "en"), "Approved", "I approve", "Permission granted",
    "Yes!", "Yeah", "Yep", "Sure", "OK", "Okay, proceed.", "Go ahead", "Yes, please.",
    "Jarvis, go ahead please!", "Do it", "Please proceed", "Affirmative", "Allow it",
    "Yes, sure.", "You may go ahead", "I accept", "Certainly", "Yes please go ahead",
    "हाँ", "जी हां।", "हाँ कर दो", "ठीक है",
])
def test_display_permission_accepts_clear_replies_once(visual, monkeypatch, reply):
    settings_store.update_settings({"vision_screen": True})
    monkeypatch.setattr(command, "takecommand", lambda: visual.append(("listen",)) or reply)
    command.allCommands("What's on my display?")
    assert [e[0] for e in visual if e[0] in {"listen", "capture", "post"}] == [
        "listen", "capture", "post",
    ]
    assert not get_interaction_state().has_state()


def test_display_reprompts_after_misheard_speech_without_replaying_request(visual, monkeypatch):
    settings_store.update_settings({"vision_screen": True})
    replies = iter(["Gonna song", "confirmed"])

    def listen():
        visual.append(("listen", get_interaction_state().state_type))
        return next(replies)

    monkeypatch.setattr(command, "takecommand", listen)
    command.allCommands("What's on my display?")
    assert [e for e in visual if e[0] in {"listen", "capture"}] == [
        ("listen", "authorization_confirmation"), ("listen", "authorization_confirmation"),
        ("capture", "screen"),
    ]
    assert len([e for e in visual if e[0] == "post"]) == 1
    assert any(e[0] == "say" and "again" in e[1] for e in visual)
    assert not get_interaction_state().has_state()


def test_permission_cannot_carry_over_to_another_image(visual, monkeypatch):
    settings_store.update_settings({"vision_screen": True, "vision_camera": True})
    replies = iter(["Okay, go ahead", "No."])
    monkeypatch.setattr(command, "takecommand", lambda: next(replies))
    command.allCommands("What's on my display?")
    command.allCommands("Look through my webcam")
    assert [e[1] for e in visual if e[0] == "capture"] == ["screen"]
    assert len([e for e in visual if e[0] == "post"]) == 1
    assert not get_interaction_state().has_state()


@pytest.mark.parametrize("replies", [
    ["No thanks"], ["Don't confirm"], ["Please don't."], ["I do not approve."],
    ["Not confirmed"], ["Confirmed, but cancel"], ["yes, no"], ["wait"], ["Never mind"],
    ["नहीं"], ["हाँ, मत करो।"], [""], ["maybe", "cancel"], ["confined", "confirming?"],
    ["can you confirm", "yes and open Chrome"], ["yes, but only if offline", "I guess so"],
])
def test_uncertain_or_refused_display_permission_never_captures(visual, monkeypatch, replies):
    settings_store.update_settings({"vision_screen": True})
    answers = iter(replies)

    def listen():
        visual.append(("listen",))
        return next(answers, "confirm")

    monkeypatch.setattr(command, "takecommand", listen)
    command.allCommands("What's on my display?")
    assert visual.count(("listen",)) == len(replies)
    assert not any(e[0] in {"capture", "post"} for e in visual)
    cancellations = [e[1] for e in visual if e[0] == "say" and "cancelled" in e[1].lower()]
    assert len(cancellations) == 1 and "no image" in cancellations[0].lower()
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


@pytest.mark.parametrize("status,body,expected", [
    (401, {}, "Access was denied"), (403, {}, "Access was denied"),
    (402, {}, "billing"), (404, {}, "model ID"), (413, {}, "too large"),
    (429, {}, "rate limited"), (503, {}, "service failed"), (504, {}, "timed out"),
    (307, {}, "redirect"), (422, {}, "rejected"),
    (400, {"error": {"message": "Model does not support image input private-data"}}, "image input"),
    (503, {"error": "No credentials for provider private-data"}, "provider connection"),
    (200, {"error": {"code": "rate_limit_exceeded", "message": "private-data"}}, "rate limited"),
    (200, {"choices": [{"finish_reason": "length", "message": {
        "reasoning_content": "private-data", "content": ""}}]}, "out of output tokens"),
    (200, {"choices": [{"finish_reason": "content_filter"}]}, "declined"),
    (200, {"choices": []}, "no usable answer"), (502, None, "service failed"),
])
def test_vision_diagnostic_is_safe_specific_and_one_shot(visual, monkeypatch, status, body, expected, capsys):
    settings_store.update_settings({"vision_screen": True})
    calls = []

    def parse():
        if body is None:
            raise ValueError("private-data")
        return body

    def post(url, **kwargs):
        calls.append(kwargs["json"]["model"])
        return SimpleNamespace(status_code=status, json=parse)

    monkeypatch.setattr(llm_client.requests, "post", post)
    command.allCommands("What's on my display?")
    assert calls == ["my/visual-model"]
    messages = [e[1] for e in visual if e[0] == "receiverText"]
    assert len(messages) == 1 and expected in messages[0]
    if status >= 300:
        assert f"HTTP {status}" in messages[0]
    log = capsys.readouterr()
    assert not any(value in str(visual) + log.out + log.err
                   for value in ("private-data", "test-only", "base64,"))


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
