"""Resolve saved-chat references locally, before model or automation routing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from time import monotonic

from engine.automation.dialogue import CANCELLATION_PHRASES, _parse_selection_index
from engine.interaction_state import InteractionState

STATE = "chat_recall"
LIMIT = 20
VISIBLE = 5
_TIMEOUT = 180
_ASK = "Which earlier conversation do you mean? Say a number or a few words from its title."
_HISTORY = re.compile(
    r"\b(?:(?:prior|previous|earlier|past|old|older|last|recent|saved|other) "
    r"(?:chats?|conversations?|discussions?|convos?)|(?:chat|conversation) history|"
    r"(?:chats?|conversations?|discussions?) (?:we had|from (?:before|yesterday|last \w+)))\b"
)


def _clean(text):
    text = " ".join(text.casefold().replace("’", "'").split()).strip(" .,!?।")
    return re.sub(r"^(?:(?:hey )?jarvis[, ]+)?(?:please )?", "", text)


def requested(text):
    """Require a reference to saved history, not just the word 'conversation'."""
    q = _clean(text)
    if re.fullmatch(
        r"(?:what (?:did we (?:discuss|talk about)|were we (?:discussing|talking about)) last time|"
        r"(?:(?:can|could) we )?(?:continue|pick up|resume) (?:from )?where we left off)", q
    ):
        return True
    if re.match(r"^(?:do you remember|can you recall|continue|resume) our (?:chat|conversation)\b", q):
        return True
    history = _HISTORY.search(q)
    if not history:
        return False
    intro = q[:history.start()]
    # Require a request about history itself. A file or a quoted phrase
    # named "previous conversation" must stay in the normal router.
    return bool(re.fullmatch(
        r"(?:(?:do|did|can|could|would|will|have) (?:you|we|i) )?"
        r"(?:(?:still )?(?:have|access|see|remember|recall|retrieve|know about|open|load|resume|continue|"
        r"find|summarize|show(?: me)?|list|go back to|pull up|bring up|tell me about|"
        r"what about|what (?:did we|were we) (?:discuss|talk about|discussing|talking about) in) )?"
        r"(?:(?:any |the )?(?:access|context|memory|details) (?:of|to|from|for|about|on|regarding) )?"
        r"(?:(?:all |any of )?(?:a|the|my|our|any|your) )?", intro
    ))


@dataclass(frozen=True)
class Reply:
    prompt: str = ""
    choices: tuple = ()
    selected: dict | None = None


def _title_words(text):
    return re.findall(r"\w+", text.casefold())


def _matches(text, items):
    key = re.sub(
        r"^(?:(?:i (?:mean|meant)|let's open) )?(?:the )?(?:(?:one|chat|conversation) )?"
        r"(?:(?:about|on|regarding|called|titled) )?(?:the )?", "", text
    )
    key = re.sub(r" (?:one|chat|conversation|please)$", "", key)
    words = set(_title_words(key))
    if not words:
        return []
    return [item for item in items if words.issubset(_title_words(item["title"]))]


def resolve(text: str, state: InteractionState, active_id: str, history) -> Reply | None:
    """Keep a stable list for spoken ordinals even if MongoDB changes between turns."""
    choosing = state.state_type == STATE
    if not choosing and state.has_state() and state.action_type != "conversation_followup":
        return None
    if not choosing and not requested(text):
        return None

    q = _clean(text)
    if choosing:
        snapshot = state.data.copy()
        state.clear()
        if q in CANCELLATION_PHRASES | {"cancel that", "stay here", "none of these"}:
            return Reply("I'll stay in this conversation.")
        if snapshot["active_id"] != active_id or monotonic() >= snapshot["expires"]:
            return Reply("That list has expired. Ask for previous chats again.")
        items, visible = snapshot["items"], snapshot["visible"]
        choice = re.sub(r"^(?:open |resume |continue )?(?:chat |conversation )?", "", q)
        choice = re.sub(r" (?:chat|conversation)$", "", choice)
        index = _parse_selection_index(choice, len(visible)) if len(choice) < 100 and choice.isascii() else None
        if index:
            return Reply(selected=visible[index - 1])
        if choice in {"most recent", "the most recent one", "latest", "most recent one"}:
            return Reply(selected=visible[0])
        matches = [] if choice.isdigit() else _matches(q, items)
        if len(matches) == 1:
            return Reply(selected=matches[0])
        if matches:
            visible = matches[:VISIBLE]
            prompt = "More than one chat matches. Which number do you mean?"
        else:
            prompt = "I couldn't match that. Choose a number shown, try another title, or say cancel."
    else:
        state.clear()
        recent = history(LIMIT + 1)
        if recent is None:
            return Reply("I can't access saved chats right now. Check History or remind me what we discussed.")
        items = [
            {"conversation_id": row["conversation_id"],
             "title": " ".join(str(row.get("title") or "Untitled conversation").split())[:160],
             "updated_at": row.get("updated_at") or row.get("created_at")}
            for row in recent
            if isinstance(row.get("conversation_id"), str)
            and row["conversation_id"] and row["conversation_id"] != active_id
        ][:LIMIT]
        if not items:
            return Reply("I couldn't find any other saved chats. What were we discussing?")
        visible, prompt = items[:VISIBLE], _ASK

    state.set(STATE, active_id=active_id, items=items, visible=visible, expires=monotonic() + _TIMEOUT)
    return Reply(prompt, tuple(visible))
