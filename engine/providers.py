"""Independent desktop chat and vision routes. The UI only reads public fields."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from urllib.parse import urlsplit

import requests

ENDPOINTS = {
    "omniroute": "http://localhost:20128/v1",
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
    "custom": "",
}
NAMES = {"omniroute": "OmniRoute", "openai": "OpenAI", "gemini": "Gemini",
         "openrouter": "OpenRouter", "custom": "Custom"}
ROLES = ("chat", "vision")
STORE = Path(__file__).resolve().parents[1] / "data" / "providers"
_LOCK = threading.RLock()


class ConfigurationError(ValueError):
    """Only constant, safe diagnostic text may cross the UI boundary."""


def local_address(url):
    host = urlsplit(url).hostname
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def valid_base(provider, url):
    if provider not in ENDPOINTS:
        raise ConfigurationError("Select a supported provider.")
    try:
        parsed = urlsplit(url)
        invalid = (not parsed.hostname or parsed.username is not None or parsed.password is not None
                   or parsed.port == 0 or len(url) > 512 or not url.isascii()
                   or any(c in url for c in "\\?#%") or any(ord(c) <= 32 or ord(c) == 127 for c in url)
                   or not re.fullmatch(r"[\w.:\[\]-]+", parsed.netloc)
                   or ".." in parsed.path.split("/") or parsed.path.endswith(("/chat/completions", "/models"))
                   or (parsed.scheme != "https" and not (parsed.scheme == "http" and local_address(url))))
    except (TypeError, ValueError):
        invalid = True
    if invalid:
        raise ConfigurationError("Use an HTTPS API base without credentials, query or resource path. HTTP is local only.")
    if provider in {"openai", "gemini", "openrouter"} and url != ENDPOINTS[provider]:
        raise ConfigurationError("Use the official base URL or choose Custom for a different endpoint.")


def valid_id(value):
    return (isinstance(value, str) and 0 < len(value) <= 256 and value == value.strip()
            and value.isprintable() and not any(ch in value for ch in "?#\\")
            and "://" not in value and not value.lower().startswith(("sk-", "bearer ", "nvapi-", "aiza")))


@dataclass(frozen=True)
class Profile:
    provider: str
    base_url: str
    model: str
    key: str = field(repr=False, default="")
    fallback: str = ""
    saved: bool = False

    def validate(self, *, listing=False):
        valid_base(self.provider, self.base_url)
        self.public()
        if (not self.key and self.provider != "custom") or self.key.startswith("your_"):
            raise ConfigurationError("Set an API key for this provider in Settings → AI connections.")
        if not self.key.isascii() or not self.key.isprintable() or len(self.key) > 4096:
            raise ConfigurationError("Check the API key format.")
        if not listing and (not valid_id(self.model) or self.model.startswith("your_")):
            raise ConfigurationError("Choose the exact model ID from the provider's model list.")
        if self.fallback and not valid_id(self.fallback):
            raise ConfigurationError("Check the fallback model ID.")
        if self.provider == "openrouter" and self.model.startswith("openrouter/") and self.model.count("/") > 1:
            raise ConfigurationError("For direct OpenRouter use vendor/model without the OmniRoute prefix.")
        return self

    def headers(self):
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    def public(self):
        if self.key and len(self.key) > 5 and any(self.key in x for x in (self.base_url, self.model, self.fallback)):
            raise ConfigurationError("Keep credentials in the API key field only.")
        return dict(provider=self.provider, base_url=self.base_url, model=self.model,
                    fallback=self.fallback, has_key=bool(self.key and not self.key.startswith("your_")),
                    saved=self.saved)


def environment(role, provider=None):
    if role not in ROLES:
        raise ConfigurationError("Choose chat or vision.")
    default = os.getenv("LLM_PROVIDER", "omniroute")
    if role == "vision":
        default = os.getenv("JARVIS_VISION_PROVIDER", default)
    name = (provider or default).strip().lower()
    if name not in ENDPOINTS:
        raise ConfigurationError("Unknown provider. Check LLM_PROVIDER or JARVIS_VISION_PROVIDER.")
    prefix = name.upper() + "_"
    def read(suffix, default=""):
        return os.getenv(prefix + suffix, default).strip()
    model = read("VISION_MODEL") if role == "vision" else read("MODEL", "Teamax" if name == "omniroute" else "")
    return Profile(name, read("BASE_URL", ENDPOINTS[name]).rstrip("/"), model, read("API_KEY"),
                   read("FALLBACK_MODEL") if role == "chat" else "")


def _protect(raw):
    import win32crypt
    return win32crypt.CryptProtectData(raw, "JARVIS desktop", None, None, None, 1)


def _unprotect(raw):
    import win32crypt
    return win32crypt.CryptUnprotectData(raw, None, None, None, 1)[1]


def _file(role):
    if role not in ROLES:
        raise ConfigurationError("Choose chat or vision.")
    return STORE / (role + ".bin")


def active(role):
    with _LOCK:
        path = _file(role)
        if not path.exists():
            return environment(role)
        try:
            data = json.loads(_unprotect(path.read_bytes()))
            if data.pop("role") != role:
                raise ValueError
            profile = Profile(**data, saved=True)
            if not profile.key:
                default = environment(role, profile.provider)
                if default.base_url == profile.base_url:
                    profile = replace(profile, key=default.key)
            return profile
        except Exception:
            raise ConfigurationError("Cannot read this Windows profile. Restore it or reset this connection.") from None


def reset(role):
    with _LOCK:
        _file(role).unlink(missing_ok=True)


def save(role, profile, *, key_from_env=False):
    profile.validate()
    with _LOCK:
        path = _file(role)
        try:
            sealed = _protect(json.dumps(dict(role=role, provider=profile.provider,
                base_url=profile.base_url, model=profile.model, fallback=profile.fallback,
                key="" if key_from_env else profile.key)).encode())
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                tmp = Path(f.name)
                try:
                    f.write(sealed)
                    f.flush()
                    os.fsync(f.fileno())
                except OSError:
                    f.close()
                    tmp.unlink(missing_ok=True)
                    raise
            try:
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        except Exception:
            raise ConfigurationError("Could not save securely. Check Windows DPAPI, pywin32 and the data folder.") from None


def draft(role, fields):
    """A blank key may reuse a credential only for its exact provider and base."""
    if not isinstance(fields, dict) or not all(isinstance(v, str) for v in fields.values()):
        raise ConfigurationError("Invalid connection fields.")
    name = fields.get("provider", "")
    url = fields.get("base_url", "").strip().rstrip("/")
    valid_base(name, url)
    key = fields.get("key", "").strip()
    from_env = False
    if not key:
        current = active(role)
        default = environment(role, name)
        if (current.provider, current.base_url) == (name, url):
            key = current.key
        elif default.base_url == url:
            key = default.key
        from_env = key == default.key and url == default.base_url
    return Profile(name, url, fields.get("model", "").strip(), key,
                   fields.get("fallback", "").strip() if role == "chat" else ""), from_env


def catalog(profile):
    """Discover IDs verbatim. No model requests, redirects or untrusted error text."""
    profile.validate(listing=True)
    try:
        response = requests.get(profile.base_url + "/models", headers=profile.headers(),
                                allow_redirects=False, timeout=(4, 12))
        status = getattr(response, "status_code", 200)
        if not 200 <= status < 300:
            raise ConfigurationError(f"Model listing returned HTTP {status}. Check the base URL and key.")
        payload = response.json()
    except ConfigurationError:
        raise
    except (requests.RequestException, ValueError):
        raise ConfigurationError("Could not list models. Check the provider connection.") from None
    rows = payload.get("data") if isinstance(payload, dict) else None
    result = {}
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict) or not valid_id(row.get("id")):
            continue
        name = row["id"]
        if len(profile.key) >= 6 and profile.key in name:
            continue
        arch, caps = row.get("architecture"), row.get("capabilities")
        inputs = row.get("input_modalities") or (arch.get("input_modalities") if isinstance(arch, dict) else None)
        outputs = row.get("output_modalities") or (arch.get("output_modalities") if isinstance(arch, dict) else None)
        image = ((isinstance(inputs, list) and "image" in inputs)
                 or (isinstance(caps, dict) and caps.get("vision") is True))
        if isinstance(outputs, list) and outputs and "text" not in outputs:
            image = False
        result[name] = bool(image or result.get(name))
    if not result:
        raise ConfigurationError("No model IDs returned. Verify the provider or enter an ID manually.")
    return result
