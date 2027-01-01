"""Connection editor and opt-in tests. No screenshots or conversation history here."""
from dataclasses import replace
import re

from engine import providers, vision
from engine.llm_client import LLMClient, LLMRequestError


_FREE = re.compile(r":free(?:-(?:none|minimal|low|medium|high|xhigh))?$", re.I)


def free_candidates(models):
    # Some OmniRoute catalogs expand each model to six reasoning levels.
    # Choose one actual listing per family. Never manufacture an ID from an alias.
    ranking = ("", "-none", "-minimal", "-low", "-medium", "-high", "-xhigh")
    seen = {}
    for name, image in models.items():
        match = _FREE.search(name)
        if not image or not match:
            continue
        family = name[:match.start()].casefold()
        rank = ranking.index(match.group()[5:].lower())
        if family not in seen or rank < seen[family][0]:
            seen[family] = (rank, name)
    return [value[1] for value in seen.values()]


def find_vision(profile, report):
    """An explicit scan sends up to four synthetic requests, never a user image."""
    models = providers.catalog(profile)
    candidates = free_candidates(models)
    if profile.model and profile.model not in models:
        report("Configured vision ID is absent from the current model list.")
    if not candidates:
        report("No image inputs marked :free were advertised. Test a specific ID in AI connections.")
    for name in candidates[:4]:
        ok, message = vision.check_vision_route(replace(profile, model=name))
        report(f"{name} — {message}")
        if ok:
            return name
        if message.startswith(("HTTP 401.", "HTTP 402.", "HTTP 429.")):
            break
    return ""


def _read(role):
    profile = providers.active(role)
    providers.valid_base(profile.provider, profile.base_url)
    return {"success": True, "profile": profile.public(), "endpoints": providers.ENDPOINTS}


def operate(operation, role, fields=None):
    """Return fixed errors instead of exposing requests, server responses or secrets."""
    try:
        if operation == "read":
            return _read(role)
        if operation == "reset":
            providers.reset(role)
            return _read(role)
        profile, from_env = providers.draft(role, fields)
        if operation == "list":
            rows = providers.catalog(profile)
            return {"success": True, "models": rows, "free": free_candidates(rows)}
        profile.validate()
        if operation == "save":
            providers.save(role, profile, key_from_env=from_env)
            return _read(role)
        if operation != "test":
            raise providers.ConfigurationError("Choose a connection operation.")
        if role == "vision":
            success, message = vision.check_vision_route(profile)
            return {"success": success, "message": message}
        # No automatic retry/fallback. A healthy backup must not mask a broken primary.
        client = LLMClient(replace(profile, fallback=""))
        client.timeout = min(client.timeout, 30)
        client.max_attempts = 1
        client.ask("Connection test. Reply with the word OK.")
        return {"success": True, "message": "The chat model returned a text response."}
    except (providers.ConfigurationError, LLMRequestError) as exc:
        return {"success": False, "message": str(exc)}
    except Exception:
        return {"success": False, "message": "Could not complete this operation. Check the connection and local storage."}
