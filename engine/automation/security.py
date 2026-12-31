from __future__ import annotations

import re

from engine.auth import recognizer
from engine.interaction_state import get_interaction_state
from .policy import describe_action, action_fingerprint


_EXPLICIT_APPROVAL = {
    "confirm", "confirmed", "confirm it", "i confirm", "i confirm it", "i confirm that",
    "approve", "approved", "approve it", "i approve", "i approve it", "i approve that",
    "authorize", "authorized", "i authorize it", "i consent", "permission granted",
    "i give permission", "i give you permission", "मैं पुष्टि करता हूँ", "मैं पुष्टि करती हूँ",
}

_ASSENT = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "alright", "affirmative"}
_PROCEED = {
    "go ahead", "go for it", "go ahead and do it", "do it", "please do",
    "proceed", "you may proceed", "you can proceed", "you can go ahead", "you may go ahead",
    "allow", "allow it", "granted", "i accept", "accepted", "absolutely", "certainly",
    "of course", "all right", "sure thing",
    "हाँ", "हां", "जी हाँ", "जी हां", "ठीक है", "कर दो", "हाँ कर दो", "हां कर दो",
    "आगे बढ़ो", "haan", "haan ji", "kar do",
}
_REFUSAL_WORDS = {
    "no", "nope", "nah", "not", "never", "nevermind", "don't", "dont",
    "cancel", "canceled", "cancelled", "stop", "abort", "deny", "denied",
    "reject", "rejected", "wait", "hold", "forget", "नहीं", "नही", "ना",
    "मत", "रुको", "रद्द", "nahi", "nahin",
}


def _normalize(text: str) -> str:
    # Keep contractions and Hindi combining marks intact.
    value = str(text or "").casefold().replace("’", "'")
    return " ".join(re.sub(r"[.,!?;:…।–—-]+", " ", value).split())


def _is_approval(reply: str, *, explicit: bool) -> bool:
    """Match the whole reply locally. Never infer consent from a substring."""
    reply = reply.removeprefix("jarvis ").removesuffix(" jarvis").removesuffix(" please")
    first, _, rest = reply.partition(" ")
    if first in _ASSENT:
        if not rest:
            return not explicit
        reply = rest
    core = reply.removeprefix("please ")
    if core in _EXPLICIT_APPROVAL:
        return True
    return not explicit and (reply in _PROCEED or core in _PROCEED or core in _ASSENT)


def _voice_approval(action, fingerprint, *, require_face: bool) -> bool:
    """Allow one clarification for unclear speech, never after a refusal or timeout."""
    from engine.command import speak, takecommand

    state = get_interaction_state()
    for attempt in range(2):
        response = takecommand()
        if isinstance(response, (tuple, list)):
            response = response[0] if response else ""
        reply = _normalize(response)
        if (state.state_type != "authorization_confirmation"
                or state.data.get("approval_fingerprint") != fingerprint[:16]
                or action_fingerprint(action) != fingerprint):
            return False
        if not reply or _REFUSAL_WORDS.intersection(reply.split()) or reply == "leave it":
            return False
        if _is_approval(reply, explicit=require_face):
            return True
        if attempt == 0:
            choices = "'confirm' or 'approve'" if require_face else "'yes' or 'go ahead'"
            speak(f"I didn't catch a clear approval. Please try again. Say {choices}, or 'cancel'.")
    return False


def request_authorization(action, *, require_face: bool = True) -> bool:
    """Obtain a one-operation voice approval, optionally followed by face auth.

    Approval is never stored or reused. The executor binds it to the action
    fingerprint and rejects any parameter mutation before execution.
    """
    # Lazy import avoids the command/security import cycle.
    from engine.command import speak

    description = describe_action(action)
    fingerprint = action_fingerprint(action)
    state = get_interaction_state()
    state.set(
        "authorization_confirmation",
        prompt=f"approve this exact operation: {description}",
        action_type=action.action_type,
        approval_fingerprint=fingerprint[:16],
    )

    try:
        is_close_application = action.action_type == "close_application"
        if is_close_application:
            speak("Say confirm or cancel to execute.")
        else:
            choices = "'confirm' or 'approve'" if require_face else "'confirm', 'yes' or 'go ahead'"
            speak(
                f"Permission required. I am about to {description}. "
                f"Say {choices} to approve, or 'cancel' to stop."
            )

        if not _voice_approval(action, fingerprint, require_face=require_face):
            # The executor returns the final cancellation to the command UI.
            if is_close_application:
                speak("Cancelled.")
            return False

        if not require_face:
            speak("Confirmed.")
            return True

        speak("Voice confirmation accepted. Starting face authentication.")
        try:
            face_result = recognizer.AuthenticateFace()
        except Exception as exc:
            print(f"Automation face authentication error: {type(exc).__name__}")
            face_result = 0

        if face_result != 1:
            speak("Face authentication failed. The action has been cancelled.")
            return False

        speak("Face authentication successful. Authorization accepted for this operation.")
        return True
    finally:
        state.clear()
