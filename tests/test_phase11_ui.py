"""Phase 11 storage and Eel contracts. Browser checks live in ui/phase11_smoke.py."""
from types import SimpleNamespace

from engine import command, mongo_store, settings_store


def test_settings_editor_does_not_overwrite_unreadable_preferences(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", path)
    path.write_text('{"voice_enabled":', encoding="utf-8")

    assert command.getSettings() == {"success": False}
    assert command.saveSettings({"vision_camera": True})["success"] is False
    assert path.read_text(encoding="utf-8") == '{"voice_enabled":'
    assert settings_store.load_settings()["vision_camera"] is False


def test_partial_ui_save_keeps_unrelated_choices(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", tmp_path / "settings.json")
    assert command.getSettings()["vision_camera"] is False
    assert command.saveSettings({"voice_enabled": False, "voice_speed": 0.96})["success"]
    assert command.saveSettings({"response_language": "hi"})["success"]
    saved = command.getSettings()
    assert saved["voice_enabled"] is False
    assert saved["voice_speed"] == 0.96
    assert saved["response_language"] == "hi"
    assert saved["vision_camera"] is False


def test_ui_distinguishes_empty_history_and_offline_storage(monkeypatch):
    monkeypatch.setattr(mongo_store, "_MONGO_AVAILABLE", False)
    assert command.getConversationHistory() is None
    assert mongo_store.get_recent_conversations() == []
    monkeypatch.setattr(mongo_store, "_MONGO_AVAILABLE", True)
    monkeypatch.setattr(mongo_store, "_collection", SimpleNamespace(aggregate=lambda _: []))
    assert command.getConversationHistory() == []


def test_history_query_failure_can_be_retried(monkeypatch):
    def offline(_):
        raise ConnectionError("Unavailable")

    monkeypatch.setattr(mongo_store, "_MONGO_AVAILABLE", True)
    collection = SimpleNamespace(aggregate=offline)
    monkeypatch.setattr(mongo_store, "_collection", collection)
    assert command.getConversationHistory() is None
    collection.aggregate = lambda _: [{"title": "Available again"}]
    assert command.getConversationHistory() == [{"title": "Available again"}]
