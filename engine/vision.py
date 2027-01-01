"""One-shot visual questions. No background capture, image files or tool calls."""
from __future__ import annotations

import base64
from io import BytesIO
import os
import re

from engine import providers
from engine.llm_client import LLMRequestError, LLMClient
from engine.settings_store import load_settings


_SOURCE = r"(?:(?:my|the|your)\s+)?(screen|display|camera|webcam)\b"
_REQUEST = re.compile(
    r"^(?:hey\s+)?(?:jarvis[,\s]+)?(?:please\s+)?(?:(?:can|could|would) you\s+)?"
    r"(?:look (?:at|through)|read|describe|scan|inspect|explain|analy[sz]e|use|check|"
    r"compare|show me|what(?:'s| is) (?:visible )?on|what (?:can |do )?you see (?:on|through|in))\s+"
    + _SOURCE + r"(?:\s+(?:and|with|to|against)\s+" + _SOURCE + r")?"
    r"(?=$|[\s,.?!:])", re.IGNORECASE,
)


def requested_sources(text):
    """Only explicit direct requests from the original typed or spoken turn."""
    request = " ".join(text.replace("’", "'").split()).strip(" .!?।")
    if re.fullmatch(
        r"(?:what am i (?:holding|showing)(?: up)? (?:to|in front of) (?:my|the) (?:camera|webcam)|"
        r"(?:मेरे |मेरी )?कैमरे (?:से देखो|में क्या (?:है|दिख रहा है)))", request, re.I,
    ):
        return ("camera",)
    if re.fullmatch(
        r"(?:(?:read|explain|translate|summarize) (?:the |this )?(?:text|message|error|code) on (?:my|the) screen|"
        r"(?:मेरी )?स्क्रीन (?:पढ़ो|देखो|पर क्या (?:है|दिख रहा है)))", request, re.I,
    ):
        return ("screen",)
    match = _REQUEST.match(request)
    if not match:
        return ()
    sources = {"screen" if item.lower() in {"display", "screen"} else "camera"
               for item in match.groups() if item}
    return tuple(name for name in ("screen", "camera") if name in sources)


def unavailable(sources, model, destination):
    if sources not in (("screen",), ("camera",), ("screen", "camera")):
        return "Please specify the screen, the camera, or both."
    settings = load_settings()
    for source in sources:
        if settings.get("vision_" + source) is not True:
            return f"Enable {source} access in Settings under Visual questions first."
    try:
        profile = providers.active("vision").validate()
    except providers.ConfigurationError:
        return "Choose a vision model and test it under Settings → AI connections before capture."
    if not model or model != profile.model or destination != _destination(profile):
        return "The vision connection changed. Ask again to approve the new destination."
    return ""


def _capture(source):
    if source == "screen":
        from PIL import ImageGrab
        return ImageGrab.grab(all_screens=False)
    if source != "camera":
        raise ValueError("Unknown capture source")

    import cv2
    from PIL import Image

    index = int(os.getenv("JARVIS_CAMERA_INDEX", "0"))
    if not 0 <= index <= 99:
        raise ValueError("Invalid camera index")
    camera = cv2.VideoCapture(index)
    try:
        if camera.isOpened():
            for _ in range(3):
                ok, frame = camera.read()
                if ok and frame is not None and frame.size:
                    return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        raise OSError("No camera frame")
    finally:
        camera.release()


def _jpeg_url(image):
    image.thumbnail((1600, 1600))
    with BytesIO() as output:
        with image.convert("RGB") as rgb:
            rgb.save(output, "JPEG", quality=85, exif=b"")
        if output.tell() > 3_000_000:
            raise ValueError("Image too large")
        return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def _image_url(source):
    with _capture(source) as image:
        return _jpeg_url(image)


def check_vision_route(profile=None):
    """Test a generated card only. No desktop, camera, history or user images."""
    import random
    from PIL import Image, ImageDraw, ImageFont

    profile = profile or providers.active("vision")
    model = profile.model
    if not model:
        return False, f"Set {profile.provider.upper()}_VISION_MODEL or choose a model in Settings → AI connections."
    digits = "".join(random.sample("123456789", 5))
    try:
        font = ImageFont.truetype("arial.ttf" if os.name == "nt" else "DejaVuSans.ttf", 112)
    except OSError:
        try:
            font = ImageFont.load_default(size=112)
        except TypeError:  # Pillow 10.0 lacks scalable default fonts.
            return False, "Could not draw the test card. Install Pillow 10.1 or newer."
    with Image.new("RGB", (640, 240), "white") as card:
        draw = ImageDraw.Draw(card)
        # Keep adjacent digits distinct when a gateway downsamples its input.
        for index, digit in enumerate(digits):
            draw.text((136 + 92 * index, 120), digit, font=font, fill="black", anchor="mm")
        url = _jpeg_url(card)
    content = [
        {"type": "text", "text": "Read the five digits in this test image. Reply with the digits only."},
        {"type": "image_url", "image_url": {"url": url}},
    ]
    try:
        answer = LLMClient(profile).ask_visual(content, model, "en")
    except LLMRequestError as exc:
        return False, str(exc)
    except Exception:
        return False, "Unexpected vision request failure. Check the selected connection."
    # Never echo provider output. Only a correct reading proves a visual round trip.
    if re.sub(r"\D", "", answer) != digits:
        return False, "A reply arrived, but it did not match the test image. Check image support for this route."
    return True, "The model read the generated image correctly."


def _failure(message, code):
    return {"success": False, "message": message, "error_code": code}


def _destination(profile):
    return {"provider": profile.provider, "base_url": profile.base_url}


def inspect_visual(action):
    """Called only by the permission-gated executor after a one-use approval."""
    from engine import command

    params = action.parameters
    sources = tuple(params.get("sources", ()))
    question = params.get("question", "")
    model = params.get("model", "")
    destination = params.get("destination")
    if not command.is_assistant_ready() or requested_sources(question) != sources:
        return _failure("Visual request cancelled.", "visual_request_invalid")
    reason = unavailable(sources, model, destination)
    if reason:
        return _failure(reason, "visual_access_disabled")
    try:
        profile = providers.active("vision")
        if destination != _destination(profile) or model != profile.model:
            return _failure("Visual access changed. Request cancelled.", "visual_access_changed")
        client = LLMClient(profile)
        client.validate_config()
    except Exception:
        return _failure("Check your vision connection settings.", "vision_config")

    content = [{"type": "text", "text": question[:1500]}]
    for source in sources:
        if not command.is_assistant_ready() or unavailable(sources, model, destination):
            return _failure("Visual access changed. Request cancelled.", "visual_access_changed")
        try:
            command._safe_display("DisplayMessage", f"Capturing one {source} image…")
            url = _image_url(source)
        except Exception:
            return _failure(f"Could not capture the {source}. Check device access and retry.",
                            "visual_capture_failed")
        content.extend([
            {"type": "text", "text": f"Source: {source}"},
            {"type": "image_url", "image_url": {"url": url}},
        ])
    if not command.is_assistant_ready() or unavailable(sources, model, destination):
        return _failure("Visual access changed. Request cancelled.", "visual_access_changed")
    try:
        response = client.ask_visual(content, model, params.get("language", "en"))
    except LLMRequestError as exc:
        return _failure(str(exc), f"vision_{exc.category}")
    except Exception:
        return _failure("Check the vision model with python run.py --test-vision in the desktop folder.",
                        "vision_provider_failed")
    return {"success": True, "message": response[:4000]}


def handle_question(question, language, sources, ready, execute):
    """Bind approval to the requested sources, model, and literal question."""
    from engine.automation.actions import AutomationAction, RiskLevel

    if not ready:
        return "Complete authentication before asking a visual question."
    try:
        profile = providers.active("vision")
    except providers.ConfigurationError as exc:
        return str(exc)
    model, destination = profile.model, _destination(profile)
    reason = unavailable(sources, model, destination)
    if reason:
        return reason
    action = AutomationAction("inspect_visual", {
        "sources": sources, "question": question, "model": model, "language": language,
        "destination": destination,
    }, RiskLevel.MEDIUM)
    result = execute(action)
    if result.get("cancelled") and not result.get("error_code"):
        return "Cancelled. No image was captured or sent."
    return result.get("message") or "The visual request was cancelled."
