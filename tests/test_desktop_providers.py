"""Desktop AI connection contracts. No user credentials, real providers or sensors."""
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

from engine import command, connections, llm_client, providers, vision


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(providers, "STORE", tmp_path / "connections")
    # A reversible stand-in to exercise the complete store on non-Windows CI.
    monkeypatch.setattr(providers, "_protect", lambda value: value[::-1])
    monkeypatch.setattr(providers, "_unprotect", lambda value: value[::-1])
    for name in providers.ENDPOINTS:
        for suffix in ("MODEL", "VISION_MODEL", "API_KEY", "BASE_URL", "FALLBACK_MODEL"):
            monkeypatch.delenv(name.upper() + "_" + suffix, raising=False)
    for key, value in {"LLM_PROVIDER":"omniroute", "JARVIS_VISION_PROVIDER":"omniroute",
                       "OMNIROUTE_API_KEY":"environment-key", "OMNIROUTE_MODEL":"chat",
                       "OMNIROUTE_VISION_MODEL":"vision"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(providers.requests, "post", lambda *a, **kw: pytest.fail("Real request"))
    monkeypatch.setattr(providers.requests, "get", lambda *a, **kw: pytest.fail("Real listing"))
    monkeypatch.setattr(vision, "_capture", lambda *a: pytest.fail("Unexpected live capture"))


def draft(provider="openrouter"):
    return dict(provider=provider, model="vendor/example", key="new-key",
                base_url=providers.ENDPOINTS[provider] or "http://localhost:1234/v1")


def reply(body, status=200):
    return SimpleNamespace(status_code=status, ok=status < 400, json=lambda: body)


@pytest.mark.parametrize("name", providers.ENDPOINTS)
def test_chat_and_vision_are_independent_with_usable_endpoints(name, monkeypatch):
    sent = []
    def post(url, **kw):
        sent.append((url, kw))
        return reply({"choices":[{"message":{"content":"Success"}}]})
    monkeypatch.setattr(providers.requests, "post", post)
    fields = draft(name)
    assert connections.operate("save", "chat", fields)["success"]
    assert providers.active("vision").model == "vision"
    assert llm_client.ask_llm("hello") == "Success"
    assert sent[0][0] == fields["base_url"] + "/chat/completions"
    assert sent[0][1]["headers"]["Authorization"] == "Bearer new-key"
    assert sent[0][1]["allow_redirects"] is False
    assert sent[0][1]["json"]["model"] == fields["model"]
    assert connections.operate("save", "vision", fields)["success"]
    assert connections.operate("reset", "chat")["success"]
    assert providers.active("chat").key == "environment-key"
    assert providers.active("vision").key == "new-key"
    assert "new-key" not in repr(providers.active("vision"))
    assert "new-key" not in json.dumps(connections.operate("read", "vision"))
    assert b"new-key" not in (providers.STORE / "vision.bin").read_bytes()
    assert connections.operate("reset", "vision")["success"]
    assert not (providers.STORE / "vision.bin").exists()


@pytest.mark.parametrize("url", ["https://user:pass@host/v1", "http://example.com",
    "http://localhost.example.com", "ftp://localhost", "file:///D:/", "https://host?key=secret",
    "https://host:999999/v1", "https://host/v1/chat/completions", "https://host#fr",
    "https://host/%2e", "http://127.0.0.1\\@remote.test", "https://exa\nmple.com"])
def test_reject_unsafe_or_non_base_urls_before_transport(url):
    fields = dict(draft("custom"), base_url=url)
    for action in ("save", "list", "test"):
        response = connections.operate(action, "vision", fields)
        assert not response["success"] and "secret" not in str(response)


def test_credentials_never_follow_provider_or_origin_changes():
    fields = draft("custom")
    providers.save("chat", providers.draft("chat", fields)[0])
    fields["key"] = ""
    assert providers.draft("chat", fields)[0].key == "new-key"
    fields["base_url"] = "https://second.example/v1"
    assert providers.draft("chat", fields)[0].key == ""
    fields.update(provider="omniroute", base_url="https://second.example/v1")
    assert not connections.operate("test", "chat", fields)["success"]
    fields.update(provider="gemini", key="secret")
    assert not connections.operate("save", "vision", fields)["success"]


def test_config_and_test_are_authenticated_and_do_not_race(monkeypatch):
    monkeypatch.setattr(command, "_assistant_ready", False)
    for action in ("read", "save", "reset", "list", "test"):
        assert not command.aiConnection(action, "vision", draft())["success"]
    monkeypatch.setattr(command, "_assistant_ready", True)
    with command._command_lock:
        assert not command.aiConnection("save", "chat", draft())["success"]
    assert not providers.STORE.exists()


def test_env_reference_is_not_copied_and_survives_rotation(monkeypatch):
    update = dict(draft("omniroute"), key="")
    assert connections.operate("save", "vision", update)["success"]
    monkeypatch.setenv("OMNIROUTE_API_KEY", "rotated")
    assert providers.active("vision").key == "rotated"
    monkeypatch.setenv("OMNIROUTE_BASE_URL", "https://changed.test/v1")
    assert not providers.active("vision").key


def test_no_plaintext_fallback_or_silent_reset(monkeypatch):
    assert connections.operate("save", "chat", draft())["success"]
    def fail(*args):
        raise OSError("private-error")
    monkeypatch.setattr(providers, "_protect", fail)
    result = connections.operate("save", "chat", draft("gemini"))
    assert not result["success"] and "private-error" not in str(result)
    assert providers.active("chat").provider == "openrouter"
    monkeypatch.setattr(providers, "_unprotect", fail)
    with pytest.raises(llm_client.LLMRequestError, match="Windows profile"):
        llm_client.ask_llm("private message")
    assert connections.operate("reset", "chat")["success"]


def test_destination_changed_after_approval_never_captures(monkeypatch):
    monkeypatch.setattr(command, "_assistant_ready", True)
    monkeypatch.setattr(vision, "load_settings", lambda: {"vision_screen":True})
    def execute(action):
        # Even keeping the exact same model string cannot authorize a new server.
        monkeypatch.setenv("OMNIROUTE_BASE_URL", "https://changed.example/v1")
        return vision.inspect_visual(action)
    result = vision.handle_question("What's on my screen?", "en", ("screen",), True, execute)
    assert "changed" in result


@pytest.mark.parametrize("status,hint", [(404,"model ID"), (503,"service failed"),
                                         (429,"rate limited"), (307,"redirect")])
def test_direct_test_respects_status_does_not_leak_or_retry(monkeypatch, status, hint):
    sent = []
    def post(url, **kwargs):
        sent.append(kwargs)
        return reply({"error":{"message":"new-key private-data"}}, status)
    monkeypatch.setattr(providers.requests, "post", post)
    result = connections.operate("test", "vision", draft())
    assert not result["success"] and hint in result["message"]
    assert "new-key" not in str(result) and "private-data" not in str(result)
    assert len(sent) == 1 and sent[0]["allow_redirects"] is False
    assert not providers.STORE.exists()


def test_route_diagnostic_handles_nested_gateway_errors(monkeypatch):
    monkeypatch.setattr(providers.requests, "post", lambda *a,**k: reply(
        {"error":"provider returned HTTP 404",
         "upstream_details":{"message":"No endpoints found for image input private-data"}}, 404))
    result = connections.operate("test", "vision", draft())
    assert "compatible image endpoint" in result["message"] and "private-data" not in str(result)


def test_discovery_uses_exact_advertised_free_ids_until_actual_pixel_success(monkeypatch):
    family = "openrouter/particle-ai/particle-1:free"
    rows = [{"id":n,"architecture":{"input_modalities":["text","image"]}} for n in
            ["bad:free", "busy:free", "paid", family+"-high", family+"-none", "unused:free"]]
    rows += [{"id":"text:free"}, {"id":"video:free", "input_modalities":["image"],
                                "output_modalities":["video"]}]
    monkeypatch.setattr(providers.requests, "get", lambda *a, **kw: reply({"data":rows}))
    monkeypatch.setattr("random.sample", lambda *a: list("54321"))
    sent, reports = [], []
    def send(url, **kw):
        data = kw["json"]
        sent.append(data["model"])
        assert data["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg")
        if len(sent) == 1:
            return reply({"choices":[{"message":{"content":"I cannot read it"}}]})
        if len(sent) == 2:
            return reply({}, 503)
        return reply({"choices":[{"message":{"content":"54321"}}]})
    monkeypatch.setattr(providers.requests, "post", send)
    assert connections.find_vision(providers.active("vision"),reports.append) == family+"-none"
    assert sent == ["bad:free","busy:free",family+"-none"]
    assert "absent" in reports[0] and "503" in reports[2]
    assert providers.active("vision").model == "vision"


def test_chat_test_no_retry_no_redirect_no_fallback(monkeypatch):
    calls = []
    monkeypatch.setattr(providers.requests, "post",
                        lambda *a, **k: calls.append(k) or reply({}, 307))
    result = connections.operate("test","chat",dict(draft(),fallback="backup"))
    assert not result["success"] and len(calls) == 1 and calls[0]["allow_redirects"] is False
    assert not providers.STORE.exists()


def test_find_vision_obeys_budget_and_stop_signals(monkeypatch):
    monkeypatch.setattr(providers, "catalog", lambda p: {f"model-{n}:free": True for n in range(10)})
    calls = []
    for message, count in (("HTTP 404.",4), ("HTTP 429.",1), ("HTTP 401.",1)):
        calls.clear()
        monkeypatch.setattr(vision,"check_vision_route", lambda p: calls.append(p.model) or (False, message))
        assert connections.find_vision(providers.active("vision"),lambda m: None) == ""
        assert len(calls) == count
