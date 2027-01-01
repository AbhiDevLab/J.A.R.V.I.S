"""Exercise the real Eel socket, voice timing and visual HUD with isolated test data.

Run from the repository root with python tests/ui/desktop_briefing_smoke.py.
No model, microphone, auth hardware, web searches or desktop actions are used.
"""

import base64
import os
import socket
import subprocess
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def serve(port, directory):
    import eel
    from PIL import Image

    from engine import briefing_session, briefing_sources, command, conversation, settings_store

    from engine import providers, desktop_web, vision
    from types import SimpleNamespace
    import random
    providers.STORE = Path(directory) / "providers"
    os.environ.update(LLM_PROVIDER="omniroute", OMNIROUTE_API_KEY="fixture-api-key",
                      OMNIROUTE_BASE_URL="http://localhost:20128/v1", OMNIROUTE_VISION_MODEL="old/id",
                      JARVIS_VISION_PROVIDER="omniroute", OMNIROUTE_MODEL="chat-fixture")
    providers._protect = providers._unprotect = lambda b: b[::-1]
    providers.catalog = lambda p: {"text": False, "mock/visual:free-none": True}
    random.sample = lambda population, k: list("12345")
    def fake_post(url, **kwargs):
        assert url == "http://localhost:20128/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer fixture-api-key"
        assert kwargs["json"]["model"] == "mock/visual:free-none"
        assert kwargs["json"]["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg")
        return SimpleNamespace(status_code=200, json=lambda: {"choices": [{"message": {"content": "12345"}}]})
    providers.requests.post = fake_post
    vision._capture = lambda *args: (_ for _ in ()).throw(AssertionError("Unexpected capture"))

    settings_store._SETTINGS_PATH = Path(directory) / "settings.json"
    settings_store.update_settings({"online_briefings": True})
    command.record_interaction_trace = lambda *a, **kw: None
    command._assistant_ready = True
    os.environ["JARVIS_TTS_ENABLED"] = "1"

    def lookup(topic, current, stop):
        if topic == "Outage":
            return {"pages": [], "news": []}
        if topic == "Slow":
            stop.wait(1.2)
        title = "Batman" if topic == "Bruce Wayne" else topic
        main = {
            "title": title,
            "description": "A character <img src=x>",
            "thumb": "fixture",
            "slot": 0,
            "url": "https://en.wikipedia.org/wiki/Test",
            "extract": "A comic book superhero appeared in 1939. Bruce Wayne is the main character. "
            "Another detail includes <img src=x>.",
        }
        other = dict(main, title="Related <script>", slot=1)
        reports = [
            {
                "title": "Sample growth reached 5.2%",
                "source": "Example",
                "url": "https://news.google.com/rss/articles/example",
                "date": "2026-12-29",
            }
        ]
        return {"pages": [main, other], "news": reports if current else []}

    def speak(text, speaking_event=None, interrupt_event=None, **kwargs):
        if speaking_event:
            time.sleep(0.09)
            speaking_event.set()
            for _ in range(40):
                if interrupt_event.is_set():
                    speaking_event.clear()
                    return True
                time.sleep(0.02)
            speaking_event.clear()
        return False

    img = BytesIO()
    Image.new("RGB", (48, 32), "#0076a7").save(img, "JPEG")
    data = "data:image/jpeg;base64," + base64.b64encode(img.getvalue()).decode()
    briefing_sources.lookup = lookup
    briefing_session.preview = lambda *a: data
    command._tts_speak = speak
    command.getConversationHistory = lambda limit: [
        {"conversation_id": "editor", "title": "Notes <b>in Notepad</b>",
         "updated_at": "2026-11-12T07:19:12Z"},
        {"conversation_id": "browser", "title": "Chrome processes",
         "updated_at": "2026-11-11T07:18:48Z"},
    ]
    conversation.load_saved_conversation = lambda cid: [
        {"user_text": "Earlier question", "assistant_text": "Saved answer for " + cid}
    ]

    def handle(text=""):
        allowed = {
            "Do we have context to prior conversations we had?",
            "The second one",
            "What do we know about Bruce Wayne?",
            "Show images of Donkey from Shrek",
            "Now Shrek",
            "Current economic state of Beijing",
            "Brief me on Slow",
            "Brief me on Outage",
            "That'll be all",
            "The first one",
        }
        if text not in allowed:
            raise ValueError("Unexpected fixture request")
        return command.allCommands(text)

    # Give this loopback fixture only the operations used by the test.
    eel._exposed_functions.clear()
    eel.init(str(ROOT / "www"))
    eel.expose("init")(lambda: eel.hideStart() and True)
    eel.expose("allCommands")(handle)
    for operation in (
        command.cancelChatChoices,
        command.loadConversation,
        command.controlBriefing,
        command.briefingImage,
        command.getSettings,
        command.aiConnection,
        command.saveSettings,
    ):
        eel.expose(operation)
    eel.start("index.html", host="127.0.0.1", port=port, mode=None, app=desktop_web.local_app(port, "fixture-launch"))


def check(port, server):
    from playwright.sync_api import expect, sync_playwright

    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError("Fixture quit before startup")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        el = page.locator
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{port}/launch/fixture-launch")
        expect(el("#Desktop")).to_be_visible()
        el("#SettingsBtn").click()
        el("#ConnectionsTab").click()
        expect(el("#ProviderModel")).to_have_value("old/id")
        expect(el("#ProviderKey")).to_have_value("")
        assert "fixture-api-key" not in page.content()
        el("#ListProviderModels").click()
        expect(el("#ConnectionResult")).to_contain_text("missing")
        el("#ListedModels").select_option("mock/visual:free-none")
        el("#TestProvider").click()
        expect(el("#ConnectionResult")).to_contain_text("read the generated image")
        el("#SaveProvider").click()
        expect(el("#ConnectionResult")).to_contain_text("applied")
        el("#ConnectionRole").select_option("chat")
        expect(el("#ProviderModel")).to_have_value("chat-fixture")
        el("#ProviderChoice").select_option("gemini")
        expect(el("#ProviderBase")).to_have_value("https://generativelanguage.googleapis.com/v1beta/openai")
        el("#ProviderKey").fill("new-secret")
        el("#ProviderChoice").select_option("custom")
        expect(el("#ProviderKey")).to_have_value("")
        el("#ConnectionRole").select_option("vision")
        expect(el("#ProviderModel")).to_have_value("mock/visual:free-none")
        page.set_viewport_size({"width":320, "height":580})
        assert el("#SettingsPanel").evaluate("e => e.scrollWidth <= e.clientWidth")
        page.set_viewport_size({"width":1366,"height":768})
        page.keyboard.press("Escape")
        el("#BriefHelp").click()
        el("#BriefExamples button").first.click()
        el("#chatbox").press("Enter")
        expect(el("#BriefSubject")).to_have_text("Batman")
        expect(el("#BriefThumbs img")).to_have_count(2)
        expect(el("#BriefFigure")).to_have_text("1939")
        expect(el("#BriefFigure")).to_be_visible()
        el("#BriefStop").click()
        expect(el("#BriefChoices button").first).to_be_enabled()
        el("#BriefExpand").click()
        expect(el("#BriefZoom")).to_be_visible()
        page.keyboard.press("Escape")
        expect(el("#BriefZoom")).to_be_hidden()
        el("#SettingsBtn").click()
        el("#SettingsVoiceEnabled").uncheck()
        expect(el("#SettingsSaveStatus")).to_have_text("Saved")
        page.keyboard.press("Escape")

        def send(text):
            el("#chatbox").fill(text)
            el("#SendBtn").click()
            expect(el("#MicBtn")).to_be_enabled()

        el("#BriefChoices button").first.click()
        expect(el("#BriefSubject")).to_have_text("Batman in film")
        expect(el("#MicBtn")).to_be_enabled()
        send("Show images of Donkey from Shrek")
        send("Now Shrek")
        expect(el("#BriefKind")).to_have_text("Image search")
        expect(el("#BriefSubject")).to_have_text("Shrek")
        expect(el("#BriefThumbs img")).to_have_count(2)
        el("#BriefThumbs button").last.click()
        expect(el("#BriefCaption")).to_have_text("Related <script>")
        expect(el("#BriefCards img, #BriefCards script")).to_have_count(0)
        send("Current economic state of Beijing")
        expect(el("#BriefFigure")).to_have_text("5.2%")
        expect(el("#BriefCards a").first).to_contain_text("Example")
        expect(el("#BriefThumbs img")).to_have_count(2)
        page.emulate_media(reduced_motion="reduce")
        for w, h in [(2560, 900), (1366, 768), (1024, 600), (360, 720), (320, 568)]:
            page.set_viewport_size({"width": w, "height": h})
            for selector in ["#BriefClose", "#BriefExpand", "#BriefNext", "#chatbox"]:
                expect(el(selector)).to_be_in_viewport()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.set_viewport_size({"width": 1366, "height": 768})
        send("That'll be all")
        expect(el("#Briefing")).to_be_hidden()
        expect(el("#Oval #JarvisHood")).to_be_visible()
        el("#chatbox").fill("Brief me on Slow")
        el("#SendBtn").click()
        expect(el("#BriefPending")).to_be_visible()
        page.keyboard.press("Escape")
        expect(el("#Briefing")).to_be_hidden()
        expect(el("#MicBtn")).to_be_enabled()
        send("Brief me on Outage")
        expect(el("#NoticeText")).to_contain_text("No matching article")
        page.keyboard.press("Escape")
        question = "Do we have context to prior conversations we had?"
        send(question)
        expect(el(".chat-choices button")).to_have_count(2)
        expect(el(".chat-choices strong").first).to_have_text("Notes <b>in Notepad</b>")
        expect(el(".chat-choices b")).to_have_count(0)
        expect(el(".chat-choices time").first).to_have_attribute("datetime", "2026-11-12T07:19:12.000Z")
        page.set_viewport_size({"width": 360, "height": 720})
        expect(el(".chat-choices button").last).to_be_in_viewport()
        send("The second one")
        expect(el("#ConversationViewerTitle")).to_have_text("Chrome processes")
        expect(el("#ConversationViewerBody")).to_contain_text("Saved answer for browser")
        el("#ConversationChatbox").fill(question)
        el("#ConversationChatbox").press("Enter")
        expect(el("#ConversationViewerBody .chat-choices button")).to_have_count(1)
        el(".chat-choices button").first.click()
        expect(el("#ConversationViewerBody")).to_contain_text("Saved answer for editor")
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        serve(int(sys.argv[1]), sys.argv[2])
    else:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as directory:
            server = subprocess.Popen([sys.executable, __file__, str(port), directory], cwd=ROOT)
            try:
                check(port, server)
                print("Desktop Eel briefing checks passed.")
            finally:
                server.terminate()
                server.wait(timeout=10)
