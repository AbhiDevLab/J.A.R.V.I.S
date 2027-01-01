"""Persistent user settings for J.A.R.V.I.S."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from threading import RLock
from typing import Any


_SETTINGS_LOCK = RLock()

ENGLISH_VOICES = {"bm_daniel", "bm_george", "bf_emma", "am_michael", "af_heart"}
HINDI_VOICES = {"hm_omega", "hm_psi", "hf_alpha", "hf_beta"}


def voice_speed(value, default=None):
    try:
        speed = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return round(speed, 2) if 0.7 <= speed <= 1.4 else default


_DEFAULT_SETTINGS: dict[str, Any] = {
    "voice_enabled": True,
    "response_language": "auto",
    "continuous_listening": False,
    "voice_en": "",
    "voice_hi": "",
    "voice_speed": None,
    "online_briefings": False,
    "vision_screen": False,
    "vision_camera": False,
}


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off", ""}:
            return False
    return default

_SETTINGS_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "settings.json"
)


def _ensure_settings_file() -> None:
    _SETTINGS_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    if _SETTINGS_PATH.exists():
        return

    _SETTINGS_PATH.write_text(
        json.dumps(
            _DEFAULT_SETTINGS,
            indent=2,
        ),
        encoding="utf-8",
    )


def _normalise_settings(
    settings: dict[str, Any],
) -> dict[str, Any]:
    english = str(settings.get("voice_en", ""))
    hindi = str(settings.get("voice_hi", ""))
    return {
        "voice_en": english if english in ENGLISH_VOICES else "",
        "voice_hi": hindi if hindi in HINDI_VOICES else "",
        "voice_speed": voice_speed(settings.get("voice_speed")),
        "online_briefings": settings.get("online_briefings") is True,
        "vision_screen": settings.get("vision_screen") is True,
        "vision_camera": settings.get("vision_camera") is True,
        "voice_enabled": bool(
            settings.get(
                "voice_enabled",
                _DEFAULT_SETTINGS["voice_enabled"],
            )
        ),
        "response_language": (
            str(
                settings.get(
                    "response_language",
                    _DEFAULT_SETTINGS[
                        "response_language"
                    ],
                )
            )
            .strip()
            .lower()
        ),
        "continuous_listening": _as_bool(
            settings.get(
                "continuous_listening",
                _DEFAULT_SETTINGS["continuous_listening"],
            ),
            _DEFAULT_SETTINGS["continuous_listening"],
        ),
    }


def load_settings(*, strict: bool = False) -> dict[str, Any]:
    """Runtime callers can use defaults. The editor must report unreadable data."""
    with _SETTINGS_LOCK:
        try:
            _ensure_settings_file()

            raw = json.loads(
                _SETTINGS_PATH.read_text(
                    encoding="utf-8"
                )
            )

            if not isinstance(raw, dict):
                raise ValueError(
                    "Settings file must contain an object."
                )

            settings = {
                **_DEFAULT_SETTINGS,
                **raw,
            }

            settings = _normalise_settings(
                settings
            )

            # Repair invalid values automatically.
            if settings["response_language"] not in {
                "auto",
                "en",
                "hi",
            }:
                settings["response_language"] = "auto"

            return settings

        except Exception as exc:
            print(
                f"Settings load error: {exc}"
            )

            if strict:
                raise
            return dict(_DEFAULT_SETTINGS)


def save_settings(
    settings: dict[str, Any],
) -> dict[str, Any]:
    with _SETTINGS_LOCK:
        try:
            _ensure_settings_file()

            normalised = _normalise_settings(settings)

            if normalised[
                "response_language"
            ] not in {
                "auto",
                "en",
                "hi",
            }:
                normalised[
                    "response_language"
                ] = "auto"

            # Power loss or a failed write must leave the previous preferences intact.
            with tempfile.NamedTemporaryFile(dir=_SETTINGS_PATH.parent, delete=False) as tmp:
                path = Path(tmp.name)
            try:
                path.write_text(json.dumps(normalised, indent=2), encoding="utf-8")
                os.replace(path, _SETTINGS_PATH)
            finally:
                path.unlink(missing_ok=True)

            return normalised

        except Exception as exc:
            print(
                f"Settings save error: {exc}"
            )

            raise


def update_settings(
    updates: dict[str, Any],
    *,
    strict: bool = False,
) -> dict[str, Any]:
    with _SETTINGS_LOCK:
        current = load_settings(strict=strict)
        for key in _DEFAULT_SETTINGS:
            if key in updates:
                current[key] = updates[key]
        return save_settings(current)
