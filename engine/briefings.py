"""Visual answers. Only original user text can start a lookup, never a model response."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from datetime import date
from time import monotonic
from uuid import uuid4

from engine import briefing_sources as sources


@dataclass(frozen=True)
class Request:
    kind: str
    topic: str = ""


@dataclass
class Board:
    request: Request
    subject: str
    pages: list
    cards: list
    choices: list
    rest: list
    created: float = field(default_factory=monotonic)

    def payload(self):
        # URLs used for fetching remain in Python. The browser gets only article
        # links, display text and indexed images supplied by the native process.
        images = [
            {key: p[key] for key in ("slot", "title", "url", "credit", "description") if key in p}
            for p in self.pages
            if "slot" in p
        ]
        return {
            "kind": self.request.kind,
            "title": self.subject,
            "images": images,
            "cards": self.cards,
            "choices": [label for label, _, _ in self.choices],
            "more": bool(self.rest),
        }


_PRIVATE = re.compile(
    r"\b(my|mine|me|our|your|i|we|password|passcode|private|address|api key|access key|secret|"
    r"email|phone number|contacts?|calendar|notes?|files?|folders?|desktop|history of my|"
    r"clipboard|token|bank account|otp|credit card|memory|screen|camera|webcam|battery)\b"
    r"|[@:/\\\n]|\d{7}|[a-z0-9_-]{32,}",
    re.IGNORECASE,
)
_ACTION = re.compile(
    r"^(open|launch|start|dial|navigate|set|turn|remember|call|text|delete|send|forget|"
    r"go to|cancel|stop|close|download|run|move|copy|rename|write|shut down|play)\b",
    re.IGNORECASE,
)
_PREFIX = re.compile(
    r"^(?:(?:thanks?|thank you|that's great|great|okay|alright)[, ]*(?:jarvis)?[.,! ]+)?"
    r"(?:(?:hey |ok |okay )?(?:jarvis|j\.a\.r\.v\.i\.s\.?)[, !]+)?"
    r"(?:(?:please|can you|could you|would you) )?",
    re.IGNORECASE,
)
# A time phrase can qualify a lookup, but can't establish news intent on its own.
_CURRENT = re.compile(r" (?:today|right now)$", re.IGNORECASE)


def _plan(kind, topic):
    topic = re.sub(r"^(?:the|some) ", "", topic.strip(" .,!?"), flags=re.IGNORECASE)
    if not topic or len(topic) > 120 or _PRIVATE.search(topic) or _ACTION.match(topic):
        return None
    return Request(kind, topic)


def _topic_request(subject):
    topic = _CURRENT.sub("", subject)
    return _plan("news" if topic != subject else "topic", topic)


def interpret(text, previous=None, enabled=False):
    raw = " ".join(text.replace("’", "'").split()).strip(" .!?।,")
    q = _PREFIX.sub("", raw, count=1)
    if re.fullmatch(
        r"(?:that(?:'ll| will|s|'s) (?:be )?all|we're done|dismiss|go to sleep|"
        r"stand down|good[ -]?bye)(?:[, .!]+(?:thanks?|thank you|jarvis|sir|for now))*",
        q,
        re.IGNORECASE,
    ):
        return Request("dismiss")
    if re.fullmatch(r"(?:hey )?jarvis", raw, re.IGNORECASE) or re.fullmatch(
        r"(?:are )?you (?:up|there|online|awake|around)(?:,? (?:my man|buddy|jarvis|sir))?",
        q,
        re.IGNORECASE,
    ):
        return Request("greet")
    if previous and enabled and monotonic() - previous.created < 300:
        option = re.sub(r"^(?:now|next)[, ]+", "", q.casefold())
        option = re.sub(
            r"^(?:(?:go |dig )?(?:deeper |further )?into |tell me (?:more )?about |"
            r"what about |how about )?(?:the |his |her |its )?",
            "",
            option,
        )
        option = re.sub(r",? please$", "", option)
        for i, (label, request, aliases) in enumerate(previous.choices):
            ordinal = (("first", "one", "1", "first one"), ("second", "two", "2", "second one"))[i]
            if option in (*ordinal, label.casefold(), *aliases):
                return request
        if re.fullmatch(
            r"(?:show (?:me )?)?(?:more )?(?:images|pictures|photos)(?: of (?:him|her|it|them))?",
            q,
            re.IGNORECASE,
        ):
            return _plan("images", previous.subject)
        if re.fullmatch(
            r"tell me more|go (?:on|deeper)|continue|more|tell me about (?:him|her|it|them)",
            q,
            re.IGNORECASE,
        ):
            if previous.rest:
                return Request("more")
            return _plan("topic", previous.subject)
    else:
        previous = None

    q = re.sub(
        r"^(?:now|next)[, ]+(?=(?:tell|show|what|who|pull|give|bring|find|brief|how|explain)\b)",
        "",
        q,
        flags=re.IGNORECASE,
    )
    match = re.fullmatch(
        r"(?:(?:pull up|bring up|show(?: me)?|find(?: me)?|look up|get(?: me)?|display|search for) )?"
        r"(?:some |the )?(?:images?|pictures?|photos?|visuals?|a photo|a picture|an image) (?:of|for|on) (.+)",
        q,
        re.IGNORECASE,
    )
    if match:
        return _plan("images", match[1])
    topic = re.sub(
        r"^(?:tell me (?:more )?(?:about )?|give me (?:a |an )?(?:briefing|update|overview) (?:on|of) |"
        r"what do (?:we|you) know about |what(?:'s| is) |show me |brief me on |how is )?(?:the )?",
        "",
        q,
        flags=re.IGNORECASE,
    )
    subject = _CURRENT.sub("", topic)
    place = re.fullmatch(
        r"(?:(?:current|latest|recent|present) )?(?:economic (?:state|outlook|situation|conditions?)|"
        r"state of the economy|economy) (?:of|in|for) (.+)",
        subject,
        re.IGNORECASE,
    )
    place = place or re.fullmatch(
        r"(.+?)(?:'s)? (?:current )?economy(?: doing)?", subject, re.IGNORECASE
    )
    if place:
        return _plan("news", place[1] + " economy")
    news = re.fullmatch(
        r"(?:(?:latest|recent|current|today's) )?(?:news|reports?|updates?|headlines?)"
        r"(?: about| on| from| for| in| of)? (.+)",
        topic,
        re.IGNORECASE,
    )
    news = news or re.fullmatch(r"(.+?) in the news", subject, re.IGNORECASE)
    if news:
        return _plan("news", _CURRENT.sub("", news[1]))
    if topic != subject and re.match(r"give me (?:an? )?update (?:on|of) ", q, re.IGNORECASE):
        return _plan("news", subject)
    explicit = re.fullmatch(
        r"(?:what do (?:we|you) know about|brief me on|give me (?:a |an )?(?:briefing|overview) "
        r"(?:on|of)|pull up|look up|research|show me information (?:about|on)) (.+)",
        q,
        re.IGNORECASE,
    )
    if explicit:
        return _topic_request(explicit[1])
    if previous:
        change = re.fullmatch(r"(?:now|next|how about|what about|and)[, ]+(.+)", q, re.IGNORECASE)
        if change and not re.match(
            r"(?:tell|show|what|who|why|how|please|can|could|give)\b", change[1], re.IGNORECASE
        ):
            return _plan(previous.request.kind, change[1])
    if enabled:
        generic = re.fullmatch(
            r"(?:tell me (?:more )?about|who (?:is|was|are)|explain|describe) (.+)", q, re.IGNORECASE
        )
        if generic:
            return _topic_request(generic[1])
    return None


def sentences(text):
    text = re.sub(r"\s*\[[\d, ]+]", "", text)
    text = re.sub(r"\b(Mr|Mrs|Ms|Dr|St|Jr|Sr|Prof|[A-Z])\.\s", r"\1· ", text)
    return [
        s.replace("· ", ". ")
        for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“])', text)
        if 15 <= len(s) < 600 and not s.endswith(("…", "..."))
    ]


def _choices(kind, subject, lead):
    def option(label, topic, mode="topic", *aliases):
        return label, _plan(mode, topic), aliases

    if kind == "images":
        choices = [option("Background", subject), option("In the news", subject, "news", "news")]
    elif subject.endswith(" economy"):
        place = subject[:-8]
        choices = [
            option("Property", place + " property market", "news", "property market", "real estate"),
            option(
                "AI firms", place + " artificial intelligence companies", "news", "ai", "ai companies"
            ),
        ]
    elif re.search(r"\bsuperhero|comic book", lead, re.IGNORECASE):
        choices = [
            option("Films", subject + " in film", "topic", "movies", "film"),
            option("Villains", "List of " + subject + " enemies", "topic", "enemies"),
        ]
    elif re.search(r"\b(city|capital|country)\b", lead, re.IGNORECASE):
        choices = [option("History", "History of " + subject), option("Images", subject, "images")]
    else:
        choices = [
            option("Images", subject, "images", "pictures"),
            option("In the news", subject, "news", "news"),
        ]
    return [c for c in choices if c[1]]


def _card(label, text, source="", url="", slot=None):
    key = re.search(
        r"(?:[$£€¥₹]\s*)?\b\d+(?:,\d{3})*(?:\.\d+)?(?:%|\s+(?:percent|trillion|billion|million)\b)",
        text,
        re.IGNORECASE,
    )
    key = key or re.search(r"\b(?:1[789]|20)\d{2}\b", text)
    return {
        "label": label,
        "text": text,
        "source": source,
        "url": url,
        "slot": slot,
        "figure": key[0] if key else "",
    }


def build(request, data):
    pages, reports = data["pages"], data["news"]
    main = pages[0] if pages else {}
    kind = request.kind
    subject = request.topic if kind == "news" else main.get("title", request.topic)
    lead = main.get("extract", "")
    cards, rest = [], []
    if kind == "images":
        for page in pages:
            if "slot" in page:
                cards.append(
                    _card(
                        "Related image" if cards else "Top match",
                        page["title"],
                        "Wikipedia",
                        page["url"],
                        page["slot"],
                    )
                )
    else:
        if kind == "news":
            for report in reports:
                day = date.fromisoformat(report["date"]).strftime("%d %b %Y")
                cards.append(_card(day, report["title"], report["source"], report["url"]))
            if not reports:
                cards.append(
                    _card("No recent reports", f"I couldn't verify a current update for {subject}.")
                )
        lines = sentences(lead)
        if not lines and main.get("description"):
            lines = [main["title"] + " — " + main["description"] + "."]
        for i, line in enumerate(lines[:4]):
            if request.topic.casefold() in line.casefold() and kind != "news":
                lines.insert(0, lines.pop(i))
                break
        for i, line in enumerate(lines):
            label = "Background" if kind == "news" else ("Overview" if i == 0 else "Detail")
            if label == "Detail" and re.search(r"\b(?:18|19|20)\d{2}\b", line):
                label = "Timeline"
            rest.append(_card(label, line, "Wikipedia", main["url"], main.get("slot")))
        take = 3 if kind == "news" else 6
        cards.extend(rest[:take])
        rest = rest[take:]
    if not cards:
        return None
    return Board(request, subject, pages, cards, _choices(kind, subject, lead), rest)


def narration(board):
    if board.request.kind == "images":
        first = board.cards[0]
        description = next(
            (p["description"] for p in board.pages if p.get("slot") == first["slot"]), ""
        )
        yield 0, f"Here you are, sir. {first['text']}" + (f". {description}." if description else ".")
        return
    background = False
    for i, card in enumerate(board.cards):
        text = card["text"]
        if card["label"] == "Background" and not background:
            text = "For background, " + text
            background = True
        elif card["url"].startswith("https://news.google.com/"):
            text = f"On {card['label']}, {card['source']} reported, {text}."
        yield i, text
    if len(board.choices) == 2:
        yield None, f"Shall I go further into {board.choices[0][0]} or {board.choices[1][0]}?"


def fetch(request, previous, stop):
    if request.kind == "more":
        if not previous or not previous.rest:
            return None
        return Board(
            previous.request,
            previous.subject,
            previous.pages,
            previous.rest[:5],
            previous.choices,
            previous.rest[5:],
        )
    return build(request, sources.lookup(request.topic, request.kind == "news", stop))


class Session:
    """Only one authenticated briefing may deliver images, narration, or follow-ups."""

    def __init__(self):
        self.uid = uuid4().hex
        self.cancel = threading.Event()
        self.silence = threading.Event()
        self.requested = set()
        self.board = None
