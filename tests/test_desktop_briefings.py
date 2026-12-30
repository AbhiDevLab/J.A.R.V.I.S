"""Desktop visual answers with no live microphone, network or desktop automation."""

import threading
from datetime import datetime, timezone
from io import BytesIO
from time import monotonic

import pytest
from PIL import Image

from engine import briefing_session, command, settings_store
from engine import briefing_sources as web
from engine import briefings as b
from engine.context_interpreter import InterpretationResult
from engine.intelligence_context import TurnIntelligenceContext
from engine.interaction_state import get_interaction_state


def sample(topic="Batman"):
    return {
        "pages": [
            {
                "title": topic,
                "description": "Example",
                "slot": 0,
                "thumb": "https://upload.wikimedia.org/wikipedia/en/img.png",
                "url": "https://en.wikipedia.org/wiki/Example",
                "extract": "Batman is a comic book superhero. His real name is Bruce Wayne. "
                "The series debuted in 1939. This is the fourth fact. "
                "This is the fifth fact. This is the sixth fact. This is the final fact.",
            }
        ],
        "news": [],
    }


@pytest.fixture
def desktop(monkeypatch, tmp_path):
    events, searches, audio = [], [], []
    monkeypatch.setattr(settings_store, "_SETTINGS_PATH", tmp_path / "settings.json")
    settings_store.update_settings({"online_briefings": True})
    monkeypatch.setattr(command, "_assistant_ready", True)
    monkeypatch.setattr(command, "_presentation", briefing_session.Presentation())
    monkeypatch.setattr(command, "_safe_display", lambda name, *args: events.append((name, args)))
    monkeypatch.setattr(command, "record_interaction_trace", lambda *a, **kw: None)
    monkeypatch.setattr(command, "_continuous_listening_event", threading.Event())
    monkeypatch.setattr(command, "_continuous_thread", None)
    monkeypatch.setattr(command, "_continuous_input_queue", command.queue.Queue())
    monkeypatch.setattr(
        command,
        "build_turn_intelligence_context",
        lambda *a, **kw: pytest.fail("Should not enter the model or action pipeline"),
    )
    monkeypatch.setenv("JARVIS_TTS_ENABLED", "1")

    def speak(text, speaking_event=None, **kwargs):
        audio.append(text)
        if speaking_event:
            speaking_event.set()
            speaking_event.clear()
        return False

    monkeypatch.setattr(command, "_tts_speak", speak)

    def lookup(topic, current, stop):
        searches.append((topic, current))
        return sample("Batman" if topic == "Bruce Wayne" else topic)

    monkeypatch.setattr(web, "lookup", lookup)
    get_interaction_state().clear()
    yield events, searches, audio
    get_interaction_state().clear()


@pytest.mark.parametrize(
    "text",
    [
        "Show images of my family",
        "Explain the API key",
        "Tell me about my files",
        "Brief me on https://example.com",
        "Open Camera",
        "Who is test@example.org?",
        "What do we know about our passwords?",
        "Pull up C:\\Users\\Pictures",
    ],
)
def test_no_personal_search_or_command(text):
    assert b.interpret(text, enabled=True) is None


@pytest.mark.parametrize("online", [False, True])
@pytest.mark.parametrize("voice", [False, True])
def test_greeting_with_today_reaches_chat(desktop, monkeypatch, online, voice):
    events, searches, audio = desktop
    settings_store.update_settings({"online_briefings": online})
    message = "how are you today?"
    answer = "All systems are running smoothly."
    monkeypatch.setattr(
        command, "build_turn_intelligence_context", lambda *a: TurnIntelligenceContext()
    )
    monkeypatch.setattr(
        command, "interpret_query",
        lambda text, **kw: InterpretationResult(text, text, "conversation", 1.0),
    )
    monkeypatch.setattr(command, "ask_llm", lambda prompt: answer)
    monkeypatch.setattr(command, "extract_memories_from_turn", lambda *a, **kw: None)
    monkeypatch.setattr(command.conversation_manager, "add_turn", lambda *a: None)
    monkeypatch.setattr("engine.mongo_store.save_chat_turn", lambda *a, **kw: None)
    monkeypatch.setattr(command, "_capture_pending_voice_reply", lambda *a: None)

    command.allCommands(message, voice_input=voice, detected_language="en")

    assert not searches
    assert audio == [answer]
    assert any(name == "assistantResponse" and args[0] == answer for name, args in events)


@pytest.mark.parametrize("text", [
    "Hey Jarvis, how are you feeling right now?",
    "What is the date today?",
    "Which applications are running right now?",
    "Give me an update on my files today",
])
def test_time_alone_does_not_request_news(text):
    assert b.interpret(text, enabled=False) is None
    assert b.interpret(text, enabled=True) is None


@pytest.mark.parametrize("text, subject", [
    ("Latest news about India today", "India"),
    ("Mars in the news right now", "Mars"),
    ("Brief me on Beijing today", "Beijing"),
    ("Give me an update on India right now", "India"),
    ("How is the Beijing economy right now?", "Beijing economy"),
    ("How is the economy of Beijing today?", "Beijing economy"),
])
def test_time_qualifies_an_explicit_news_request(text, subject):
    assert b.interpret(text, enabled=True) == b.Request("news", subject)


def test_voice_sequence_and_contextual_options(desktop, monkeypatch):
    events, searches, audio = desktop
    replies = iter(
        ["What do we know about Bruce Wayne?", "The second one", "That’ll be all, thanks Jarvis."]
    )
    monkeypatch.setattr(command, "_capture_pending_voice_reply", lambda *a: (next(replies), "en"))
    command.allCommands("Hey Jarvis, you up?", voice_input=True, detected_language="en")
    assert audio[0] == "For you, sir. Always." and "Bruce Wayne" in audio[1]
    assert searches == [("Bruce Wayne", False), ("List of Batman enemies", False)]
    assert ("hideBriefing", ()) in events
    assert command._presentation.active is None
    assert [args[1] for name, args in events if name == "focusBriefing"][:4] == [0, 1, 2, 3]


def test_images_then_current_affairs_and_dismissal(desktop, monkeypatch):
    events, searches, audio = desktop
    command._continuous_listening_event.set()
    monkeypatch.setattr(command, "_continuous_thread", threading.current_thread())
    for text in (
        "Jarvis you there my man?",
        "Pull up images of Donkey from Shrek",
        "Thanks Jarvis. Now Shrek.",
        "That’s great. Now tell me about the current economic state of Beijing.",
        "AI firms",
        "That will be all. Thank you, Jarvis.",
    ):
        command.allCommands(text, voice_input=True, detected_language="en")
    assert searches == [
        ("Donkey from Shrek", False),
        ("Shrek", False),
        ("Beijing economy", True),
        ("Beijing artificial intelligence companies", True),
    ]
    assert not command._continuous_listening_event.is_set()
    assert not settings_store.load_settings()["continuous_listening"]
    assert [args[1]["kind"] for name, args in events if name == "showBriefing"] == [
        "images",
        "images",
        "news",
        "news",
    ]
    assert any("verify a current update" in line for line in audio)


def test_explicit_consent_and_private_settings(desktop):
    _, searches, audio = desktop
    settings_store._SETTINGS_PATH.unlink()
    assert settings_store.load_settings()["online_briefings"] is False
    assert settings_store.update_settings({"online_briefings": "true"})["online_briefings"] is False
    command.allCommands("Show me images of Paris")
    assert not searches
    assert audio[0].startswith("Enable online briefings")
    assert command.briefingImage("old", 0) == ""
    assert b.interpret("Explain gravity", enabled=False) is None


def test_unauthenticated_and_pending_selection_keep_precedence(desktop, monkeypatch):
    _, searches, _ = desktop
    fallback = []

    def regular_pipeline(text, *args, **kwargs):
        fallback.append(text)
        raise RuntimeError("End of regular route fixture")

    monkeypatch.setattr(command, "build_turn_intelligence_context", regular_pipeline)
    monkeypatch.setattr(command, "_assistant_ready", False)
    command.allCommands("Show images of Paris")
    monkeypatch.setattr(command, "_assistant_ready", True)
    get_interaction_state().set("selection", candidates=["One", "Two"])
    command.allCommands("Show images of Paris")
    assert searches == [] and get_interaction_state().state_type == "selection"
    assert fallback == ["Show images of Paris"] * 2


def test_disabled_narration_keeps_text_and_no_repeated_lookup(desktop):
    events, searches, audio = desktop
    settings_store.update_settings({"voice_enabled": False})
    command.allCommands("Brief me on Batman")
    old = command._presentation.active.uid
    command.allCommands("Tell me more")
    assert searches == [("Batman", False)]
    assert not audio
    assert command._presentation.active.board.cards[0]["text"] == "This is the final fact."
    assert any(name == "finishBriefing" for name, _ in events)
    assert not command.controlBriefing(old, True)
    assert command.saveSettings({"online_briefings": False})["success"]
    assert command._presentation.active is None


def test_only_active_image_slots_and_no_thumbnail_urls_in_hud(desktop, monkeypatch):
    events, _, _ = desktop
    command.allCommands("Show images of Batman")
    uid, board, _ = next(args for name, args in events if name == "showBriefing")
    assert "thumb" not in board["images"][0]
    monkeypatch.setattr(briefing_session, "preview", lambda url, stop: "JPEG")
    for bad in ["https://example.org/x", -1, True, 2]:
        assert not command.briefingImage(uid, bad)
    assert command.briefingImage(uid, 0) == "JPEG"
    assert not command.briefingImage(uid, 0)
    assert command.controlBriefing(uid, True)
    assert not command.briefingImage(uid, 0)


def test_interrupt_during_synthesis_stops_remaining_audio(desktop, monkeypatch):
    events, _, _ = desktop
    played = []

    def interrupt(text, interrupt_event, **kwargs):
        played.append(text)
        command.controlBriefing(command._presentation.active.uid)
        interrupt_event.clear()
        assert interrupt_event.is_set()
        return True

    monkeypatch.setattr(command, "_tts_speak", interrupt)
    command.allCommands("What do we know about Bruce Wayne?")
    assert len(played) == 1 and command._presentation.active.board
    assert not any(name == "focusBriefing" for name, _ in events)


def test_voice_interrupt_returns_once_to_continuous_owner(desktop, monkeypatch):
    events, _, _ = desktop
    command._continuous_listening_event.set()
    monkeypatch.setattr(command, "_continuous_thread", threading.current_thread())
    monkeypatch.setattr(command, "_tts_speak", lambda *a, **kw: True)
    monkeypatch.setattr(
        command, "_capture_pending_voice_reply", lambda *a: pytest.fail("duplicate capture")
    )
    command.allCommands("Brief me on Mars", voice_input=True)
    assert sum(name == "finishBriefing" for name, _ in events) == 1


def test_topic_expiry_and_no_action_from_shortcut():
    board = b.build(b.Request("topic", "Bruce Wayne"), sample())
    assert board.cards[2]["figure"] == "1939"
    assert b.interpret("his films", board, True).topic == "Batman in film"
    assert b.interpret("Now open camera", board, True) is None
    board.created = monotonic() - 301
    assert b.interpret("Now Shrek", board, True) is None


def test_reports_reject_old_future_unrelated_and_offsite():
    def item(title, day, domain="news.google.com"):
        return (
            f"<item><title>{title} - Paper</title><pubDate>{day} 08:00:00 GMT</pubDate>"
            f"<link>https://{domain}/rss/articles/sample</link><source>Paper</source></item>"
        )

    latest = item("Beijing GDP increases 4.9%", "29 Dec 2026")
    xml = (
        "<rss><channel>"
        + latest * 2
        + item("Beijing GDP", "16 Nov 2026")
        + item("Beijing GDP", "1 Jan 2027")
    )
    xml += item("Beijing discusses global economy", "27 Dec 2026") + item(
        "London economy", "25 Dec 2026"
    )
    xml += item("Beijing economy", "26 Dec 2026", "news.google.com.example.net") + "</channel></rss>"
    now = datetime(2026, 12, 30, tzinfo=timezone.utc)
    news = web.parse_reports(xml.encode(), "Beijing economy", now)
    assert len(news) == 1 and news[0]["source"] == "Paper"
    board = b.build(b.Request("news", "Beijing economy"), {"news": news, "pages": []})
    assert board.cards[0]["figure"] == "4.9%" and "29 Dec 2026" in next(b.narration(board))[1]
    with pytest.raises(ValueError):
        web.parse_reports(b"<!DOCTYPE test><rss/>", "test", now)


def test_thumbnail_boundaries_and_raster_only(monkeypatch):
    stop = threading.Event()
    for url in (
        "file:///pic.jpg",
        "https://upload.wikimedia.org@example.com/wikipedia/img.png",
        "https://upload.wikimedia.org/wikipedia/%2E%2E/admin",
    ):
        with pytest.raises(ValueError):
            web.preview(url, stop)
    url = "https://upload.wikimedia.org/wikipedia/en/example.jpg"
    monkeypatch.setattr(web, "_get", lambda *a: b"<svg></svg>")
    with pytest.raises(OSError):
        web.preview(url, stop)
    output = BytesIO()
    Image.new("RGB", (2, 2)).save(output, "PNG")
    monkeypatch.setattr(web, "_get", lambda *a: output.getvalue())
    assert web.preview(url, stop).startswith("data:image/jpeg;base64,")


def test_closing_during_followup_discards_late_audio(desktop, monkeypatch):
    _, searches, _ = desktop

    def late(*args):
        assert command.controlBriefing(command._presentation.active.uid, True)
        return "Show images of London", "en"

    monkeypatch.setattr(command, "_capture_pending_voice_reply", late)
    command.allCommands("Brief me on Mars", voice_input=True)
    assert searches == [("Mars", False)]
    assert command._presentation.active is None


def test_speech_failure_does_not_repeat_for_every_card(desktop, monkeypatch):
    events, _, audio = desktop

    def broken_tts(text, **kwargs):
        audio.append(text)
        raise OSError("No speaker")

    monkeypatch.setattr(command, "_tts_speak", broken_tts)
    command.allCommands("Brief me on Mars")
    assert len(audio) == 1
    assert any(name == "showBriefing" for name, _ in events)
    assert any(name == "DisplayMessage" for name, _ in events)


def test_explicit_lookup_cannot_be_enabled_before_sign_in(desktop, monkeypatch):
    command.saveSettings({"online_briefings": False})
    monkeypatch.setattr(command, "_assistant_ready", False)
    assert not command.saveSettings({"online_briefings": True})["success"]
    assert not settings_store.load_settings()["online_briefings"]
