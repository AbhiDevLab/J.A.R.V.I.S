"""Browser checks for the desktop HUD. No devices, live commands or model calls."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WWW = Path(__file__).resolve().parents[2] / "www"

BRIDGE = """
const calls = [];
let settings = {voice_enabled:true, response_language:"auto", vision_camera:false};
let rejectSave = false, rejectRead = false, rejectCommand = false;
const eel = window.eel = {
  expose(fn) { this[fn.name] = fn; },
  init: () => async () => { eel.hideLoader(); eel.showTryAgain(); },
  retryVoiceAuth: () => async () => {
    eel.hideTryAgain(); eel.hideFaceAuth(); eel.hideFaceAuthSuccess(); eel.hideStart();
  },
  getConversationHistory: () => async () => {
    if (rejectRead) throw Error();
    return [{title:"Saved <b>chat</b>", conversation_id:"first", message_count:2}];
  },
  loadConversation: id => async () => ({success:true, conversation_id:id, messages:[
    {role:"user", content:"First", timestamp:"2026-01-01T10:00:00Z"},
    {role:"assistant", content:"**Hello**", timestamp:"2026-01-01T10:00:01Z"}]}),
  startNewConversation: () => async () => ({success:true,conversation_id:"fresh"}),
  getSettings: () => async () => ({...settings}),
  saveSettings: data => async () => {
    if (rejectSave) return {success:false};
    Object.assign(settings, data);
    return {success:true, settings:{...settings}};
  },
  setContinuousListening: enabled => async () => ({success:true, enabled}),
  playAssistantSound: () => {},
  allCommands: message => async () => {
    calls.push(message);
    if (rejectCommand) return {success:false,message:"Please wait"};
    if (!message) {
      eel.DisplayMessage("Listening ...."); eel.DisplayMessage("Recognizing ....");
      eel.animateRecognizedQuery("Voice question");
    }
    eel.senderText(message || "Voice question");
    await new Promise(resolve => setTimeout(resolve, 60));
    eel.assistantResponse("**Done** <img src=x onerror='alert(1)'>\\n\\n" +
      "~~~js\\nalert(1)\\n~~~\\n\\n" + "Long response. ".repeat(800));
    eel.ShowHood();
  }
};
"""


def open_hud(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def serve(route):
        url = urlsplit(route.request.url)
        if url.netloc != "localhost:8000":
            errors.append(f"Unexpected external request: {url.netloc}")
            return route.abort()
        if url.path == "/eel.js":
            return route.fulfill(body=BRIDGE, content_type="application/javascript")
        path = (WWW / url.path.lstrip("/")).resolve()
        if not path.is_relative_to(WWW) or not path.is_file():
            return route.fulfill(status=404)
        return route.fulfill(path=path)

    page.add_init_script("""
      window.framesDrawn = 0;
      const clear = CanvasRenderingContext2D.prototype.clearRect;
      CanvasRenderingContext2D.prototype.clearRect = function(...args) {
        if (this.canvas.id === 'canvasOne') window.framesDrawn++;
        return clear.apply(this, args);
      };
    """)
    page.route("**/*", serve)
    page.goto("http://localhost:8000/index.html")
    expect(page.locator("#Desktop")).to_be_hidden()
    page.keyboard.press("Alt+j")
    assert page.evaluate("calls.length") == 0
    page.locator("#TryAgain").click()
    expect(page.locator("#chatbox")).to_be_focused()
    return page, errors


def check_hud(browser):
    page, errors = open_hud(browser)
    el = page.locator
    page.wait_for_function("framesDrawn >= 3")
    el("#SettingsBtn").click()
    page.wait_for_timeout(300)
    count = page.evaluate("framesDrawn")
    page.wait_for_timeout(150)
    assert page.evaluate("framesDrawn") == count
    page.keyboard.press("Escape")
    page.wait_for_function("framesDrawn > " + str(count))
    # Wait for the media query event and its final static redraw before sampling.
    page.evaluate("""window.motionSettled = new Promise(resolve => {
      matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change',
        () => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))), { once: true });
    }); true""")
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_function("() => window.motionSettled", timeout=5000)
    count = page.evaluate("framesDrawn")
    page.wait_for_timeout(150)
    assert page.evaluate("framesDrawn") == count
    for width, height in [(1440, 900), (360, 720), (320, 568), (740, 360), (1024, 600)]:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_function("document.querySelector('#canvasOne').width > 0")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        for selector in ("#MicBtn", "#SettingsBtn", "#ContinuousListeningBtn", "#canvasOne"):
            rect = el(selector).bounding_box()
            assert rect and 0 <= rect["x"] and rect["x"] + rect["width"] <= width
            assert rect["height"] > 20 and rect["y"] + rect["height"] <= height
    assert not page.evaluate("document.getAnimations().length")
    page.set_viewport_size({"width": 360, "height": 720})
    el("[data-draft]").first.click()
    assert page.evaluate("calls.length") == 0
    el("#chatbox").press("Enter")
    page.evaluate("document.querySelector('#TextInput').requestSubmit()")
    expect(el("#HoodResponseBody strong")).to_have_text("Done")
    assert page.evaluate("calls.length") == 1
    expect(el("#HoodResponseBody img")).to_have_count(0)
    assert el("#HoodResponseBody").evaluate("n => n.scrollHeight > n.clientHeight && n.clientHeight > 0")
    expect(el("#HoodResponseBody pre")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(el("#Oval")).to_be_visible()
    page.evaluate("rejectCommand = true")
    el("#chatbox").fill("My draft")
    el("#chatbox").press("Enter")
    expect(el("#chatbox")).to_have_value("My draft")
    expect(el("#NoticeText")).to_have_text("Please wait")
    page.keyboard.press("Escape")
    page.evaluate("rejectCommand = false")
    el("#chatbox").fill("")
    page.keyboard.press("Alt+j")
    expect(el("#Query")).to_have_text("Voice question")
    expect(el("#HoodResponse")).to_be_visible()
    page.keyboard.press("Escape")

    el("#SettingsBtn").click()
    expect(el("#SettingsVisionCamera")).not_to_be_checked()
    el("#SettingsVoiceEnabled").uncheck()
    expect(el("#SettingsSaveStatus")).to_have_text("Saved")
    page.evaluate("rejectSave = true")
    el("#SettingsVisionCamera").click()
    expect(el("#RetrySettings")).to_be_visible()
    expect(el("#SettingsVisionCamera")).not_to_be_checked()
    page.evaluate("rejectSave = false")
    el("#RetrySettings").click()
    expect(el("#SettingsVoiceEnabled")).not_to_be_checked()
    page.keyboard.press("Escape")
    expect(el("#SettingsBtn")).to_be_focused()
    el("#ContinuousListeningBtn").click()
    expect(el("#MicBtn")).to_be_disabled()
    expect(el("#ConversationContinuousListeningBtn")).to_have_attribute("aria-pressed", "true")
    el("#ContinuousListeningPauseBtn").click()
    expect(el("#MicBtn")).to_be_enabled()
    page.evaluate("rejectSave = true")
    el("#ContinuousListeningBtn").click()
    expect(el("#NoticeText")).to_contain_text("Listening paused")
    expect(el("#ContinuousListeningBtn")).to_have_attribute("aria-pressed", "false")
    page.keyboard.press("Escape")
    page.evaluate("rejectSave = false")

    page.evaluate("rejectRead = true")
    el("#ChatBtn").click()
    expect(el("#RetryHistory")).to_be_visible()
    page.evaluate("rejectRead = false")
    el("#RetryHistory").click()
    expect(el("#conversation-history strong")).to_have_text("Saved <b>chat</b>")
    el("#SearchHistory").fill("missing")
    expect(el("#conversation-history button")).to_be_hidden()
    el("#SearchHistory").fill("")
    el("#conversation-history button").click()
    expect(el("#ConversationViewerBody time")).to_have_count(2)
    el("#ConversationChatbox").fill("Follow up")
    el("#ConversationChatbox").press("Enter")
    expect(el("#ConversationViewerBody article")).to_have_count(4)
    el("#ConversationViewerHistory").click()
    page.keyboard.press("Escape")
    expect(el("#ConversationViewer")).to_be_visible()
    page.keyboard.press("Escape")
    expect(el("#Oval")).to_be_visible()
    el("#ChatBtn").click()
    el("#NewConversationBtn").click()
    expect(el("#ConversationViewerBody article")).to_have_count(0)
    page.evaluate("eel.DisplayMessage('Speech input failed. Please try speaking again or type your request.')")
    expect(el("#Notice")).to_be_visible()
    expect(el("#NoticeText")).to_contain_text("Speech input failed")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        check_hud(browser)
        browser.close()
        print("Phase 11 browser checks passed.")
