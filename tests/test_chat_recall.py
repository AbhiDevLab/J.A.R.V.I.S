"""Desktop recall across typed, one-shot and continuous turns, without live MongoDB."""
import threading
from types import SimpleNamespace

import pytest

from engine import chat_recall, command, mongo_store
from engine.conversation import ConversationManager
from engine.interaction_state import get_interaction_state

QUESTION = "do we have context to prior conversations we had?"


@pytest.fixture
def desktop(monkeypatch):
    manager = ConversationManager()
    manager.add_turn("This chat", "Current reply")
    rows = [
        {"conversation_id": manager.conversation_id, "title": "This chat"},
        {"conversation_id": "editor", "title": "why did you open notepad?"},
        {"conversation_id": "browser", "title": "which processes belong to Chrome?"},
        {"conversation_id": "a", "title": "How are you?", "updated_at": "2026-11-10T08:12:00Z"},
        {"conversation_id": "b", "title": "How are you?", "updated_at": "2026-11-09T08:12:00Z"},
        {"conversation_id": "app", "title": "close telegram"},
    ]
    calls, events, spoken = [], [], []

    def load(cid):
        calls.append(cid)
        return [{"user_text": "Previous question", "assistant_text": "Result for " + cid}]

    def unexpected(*args, **kwargs):
        pytest.fail("History selection reached an external or automation path")

    monkeypatch.setattr(command, "conversation_manager", manager)
    monkeypatch.setattr(command, "_assistant_ready", True)
    monkeypatch.setattr(command, "_continuous_listening_event", threading.Event())
    monkeypatch.setattr(command, "record_interaction_trace", lambda *a, **kw: None)
    monkeypatch.setattr(command, "_safe_display", lambda *a: events.append(a))
    monkeypatch.setattr(command, "speak", lambda text, **kw: spoken.append(text))
    monkeypatch.setattr(command, "ask_llm", unexpected)
    monkeypatch.setattr(command, "interpret_query", unexpected)
    monkeypatch.setattr(command, "execute_action", unexpected)
    monkeypatch.setattr(command, "takecommand", unexpected)
    monkeypatch.setattr(command, "load_settings", lambda: {"online_briefings": True})
    monkeypatch.setattr(mongo_store, "get_recent_conversations", lambda *a, **kw: list(rows))
    monkeypatch.setattr(mongo_store, "get_conversation", load)
    monkeypatch.setattr(mongo_store, "save_chat_turn", unexpected)
    state = get_interaction_state()
    state.clear()
    yield SimpleNamespace(manager=manager, rows=rows, calls=calls, events=events, spoken=spoken, state=state)
    state.clear()


@pytest.mark.parametrize("query", [
    QUESTION, "Do you remember our previous chats?", "Can we pick up where we left off?",
    "What did we talk about last time?", "Open my chat history",
    "Jarvis, please show me our past conversations.", "Do you still have our old convos?",
])
def test_history_questions(query):
    assert chat_recall.requested(query)


@pytest.mark.parametrize("query", [
    "What did we just discuss?", "Please summarize this chat", "How does chat history work?",
    "Delete my previous chat", "Open a file named previous conversation", "Do you remember my name?",
    "Tell me about the history of India", "What did we discuss earlier in this chat?",
])
def test_regular_requests_stay_out_of_history(query):
    assert not chat_recall.requested(query)


@pytest.mark.parametrize("reply, expected", [
    ("the second one", "browser"), ("1", "editor"), ("number two", "browser"),
    ("The one about Notepad", "editor"), ("Chrome", "browser"), ("close telegram", "app"),
])
def test_selects_from_stable_history_without_running_a_title(desktop, reply, expected):
    d = desktop
    command.allCommands(QUESTION)
    prompt, choices = next(e[1:] for e in d.events if e[0] == "showChatChoices")
    assert "Which earlier conversation" in prompt
    assert [row["conversation_id"] for row in choices] == ["editor", "browser", "a", "b", "app"]
    assert d.calls == [] and d.state.as_context() == ""
    assert d.spoken == [prompt] and "notepad" not in prompt
    d.rows.reverse()
    command.allCommands(reply)
    assert d.calls == [expected] and not d.state.has_state()
    assert d.manager.conversation_id == expected
    assert "Current reply" not in d.manager.build_context()
    assert "Result for " + expected in d.manager.build_context()
    result = next(e[2] for e in d.events if e[0] == "resumeSavedChat")
    assert result["messages"][-1]["content"] == "Result for " + expected


def test_duplicate_titles_are_narrowed_then_selected_by_number(desktop):
    command.allCommands(QUESTION)
    command.allCommands("How are you?")
    assert not desktop.calls
    choices = [e[2] for e in desktop.events if e[0] == "showChatChoices"][-1]
    assert [row["conversation_id"] for row in choices] == ["a", "b"]
    command.allCommands("second")
    assert desktop.calls == ["b"]


def test_no_match_and_cancel_leave_session_intact(desktop):
    command.allCommands(QUESTION)
    command.allCommands("the one about Mars")
    assert "couldn't match" in desktop.spoken[-1]
    command.allCommands("Never mind.")
    assert not desktop.calls and not desktop.state.has_state()
    assert "Current reply" in desktop.manager.build_context()


@pytest.mark.parametrize("case", ["offline", "empty", "missing"])
def test_empty_offline_and_disappearing_chat_are_distinct(desktop, monkeypatch, case):
    if case == "offline":
        monkeypatch.setattr(command, "getConversationHistory", lambda limit: None)
    if case == "empty":
        desktop.rows[1:] = []
    command.allCommands(QUESTION)
    if case == "missing":
        monkeypatch.setattr(mongo_store, "get_conversation", lambda cid: [])
        command.allCommands("1")
    expected = {"offline": "can't access", "empty": "any other saved", "missing": "couldn't reopen"}
    assert expected[case] in desktop.spoken[-1]
    assert not desktop.state.has_state() and "Current reply" in desktop.manager.build_context()


def test_immediate_spoken_choice_needs_no_second_wake(desktop, monkeypatch):
    monkeypatch.setattr(command, "takecommand", lambda **kw: ("the first one", "en"))
    command.allCommands(QUESTION, voice_input=True, detected_language="en")
    assert desktop.calls == ["editor"]


def test_followup_has_only_reopened_chat_as_conversation_context(desktop, monkeypatch):
    command.allCommands(QUESTION)
    command.allCommands("the one about Notepad")
    prompts = []
    monkeypatch.setenv("JARVIS_INTERPRETATION_MODE", "off")
    monkeypatch.setattr("engine.intelligence_context.build_memory_context", lambda q: "")
    monkeypatch.setattr("engine.intelligence_context.build_user_profile_context", lambda q: "")
    monkeypatch.setattr(command, "ask_llm", lambda prompt: prompts.append(prompt) or "A saved reply.")
    monkeypatch.setattr(command, "extract_memories_from_turn", lambda *a, **k: None)
    monkeypatch.setattr(mongo_store, "save_chat_turn", lambda *a, **k: None)
    command.allCommands("What did we discuss?")
    assert len(prompts) == 1
    assert "Result for editor" in prompts[0]
    assert "Current reply" not in prompts[0] and "Chrome" not in prompts[0]


def test_title_search_can_reach_an_older_chat(desktop):
    desktop.rows.append({"conversation_id": "old", "title": "Orion project notes"})
    command.allCommands(QUESTION)
    assert len(desktop.state.data["visible"]) == 5
    command.allCommands("the Orion one")
    assert desktop.calls == ["old"]


def test_voice_timeout_preserves_picker_until_cancel_or_reply(desktop, monkeypatch):
    monkeypatch.setattr(command, "takecommand", lambda **kw: ("", ""))
    command.allCommands(QUESTION, voice_input=True)
    assert desktop.state.state_type == chat_recall.STATE
    command.allCommands("2")
    assert desktop.calls == ["browser"]


def test_continuous_capture_uses_existing_listener(desktop):
    command._continuous_listening_event.set()
    command.allCommands(QUESTION, voice_input=True)
    assert desktop.state.state_type == chat_recall.STATE
    command.allCommands("2", voice_input=True)
    assert desktop.calls == ["browser"]


def test_choice_cleared_on_new_chat_or_dismissal(desktop):
    command.allCommands(QUESTION)
    command.cancelChatChoices()
    assert not desktop.state.has_state()
    command.allCommands(QUESTION)
    command.startNewConversation()
    assert not desktop.state.has_state()
    assert desktop.calls == []


def test_expired_choices_never_select(desktop, monkeypatch):
    command.allCommands(QUESTION)
    monkeypatch.setattr(chat_recall, "monotonic", lambda: float("inf"))
    command.allCommands("first")
    assert "expired" in desktop.spoken[-1]
    assert not desktop.calls and not desktop.state.has_state()


@pytest.mark.parametrize("state_type", ["selection", "confirmation", "authorization_confirmation"])
def test_pending_task_wins(desktop, state_type):
    desktop.state.set(state_type, candidates=["old"])
    assert chat_recall.resolve(QUESTION, desktop.state, "id", None) is None
    assert desktop.state.candidates == ["old"]
