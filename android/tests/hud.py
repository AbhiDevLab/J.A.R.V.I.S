"""Exercise packaged assets in Chromium with an isolated, simulated Android bridge."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ASSETS = Path(__file__).resolve().parents[1] / "app/src/main/assets"
STUB = """
window.calls = [];
window.voiced = [];
window.actionArgs = [];
window.cloudArgs = [];
window.speech = [];
window.Phone = {send(raw) {
    const {op,id,args} = JSON.parse(raw);
    calls.push(op);
    let value = true, error = null;
    if (op === 'load') value = {state:JSON.parse(localStorage.getItem('sample')||'{}'),large:false};
    if (op === 'save') localStorage.setItem('sample',JSON.stringify(args.state));
    if (op === 'local') value = 'Local answer <img src=x> to ' + args.text;
    if (op === 'action') { actionArgs.push(args); value = 'Cancelled.'; }
    if (op === 'battery') value = 'Battery is at 78%.';
    if (op === 'listen') {
        if (speech.length) value = speech.shift();
        else error = 'Microphone permission denied';
    }
    if (op === 'speak') voiced.push(args);
    if (op === 'desktop') value = {ok:true, chats:[], memories:[{id:"sync1",text:"PC note"}]};
    if (op === 'pick') value = 'aW1hZ2U=';
    if (op === 'cloud') { cloudArgs.push(args); error = 'Cancelled'; }
    if (op === 'status') value = {large:false, provider:"Test", model:"fake", pc:"192.168.1.20"};
    setTimeout(() => {
      const msg = JSON.stringify({type:'answer',value:{id,value,error}});
      receive(btoa(unescape(encodeURIComponent(msg))));
    }, 10);
}};
"""


def run(browser):
    page = browser.new_page(reduced_motion="reduce", viewport={"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.add_init_script(STUB)

    def serve(route):
        url = urlsplit(route.request.url)
        path = ASSETS / url.path.lstrip("/")
        if url.hostname == "appassets.androidplatform.net" and path.is_file() and path.parent == ASSETS:
            route.fulfill(path=path)
        else:
            errors.append(url.path)
            route.abort()

    page.route("**/*", serve)
    page.goto("https://appassets.androidplatform.net/index.html")
    el = page.locator
    expect(el("#mic")).to_be_enabled()
    for w,h in [(390,844),(320,568),(768,1024),(780,360),(360,270)]:
        page.set_viewport_size({"width":w,"height":h})
        expect(el("#prompt")).to_be_in_viewport()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.set_viewport_size({"width":390,"height":844})
    el("[data-text]").first.click()
    expect(el("#prompt")).to_have_value("Check battery")
    el("#send").click()
    expect(el(".assistant p").last).to_contain_text("78%")
    el("#prompt").fill("Remember that my name is Abhi")
    el("#prompt").press("Enter")
    expect(el(".assistant p").last).to_contain_text("remember")
    page.reload()
    expect(el("#mic")).to_be_enabled()
    el("#prompt").fill("What is my name?")
    el("#send").click()
    expect(el(".assistant p").last).to_have_text("Your name is Abhi.")
    el("#prompt").fill("Explain gravity")
    el("#send").click()
    expect(el(".assistant p").last).to_contain_text("Local answer")
    expect(el("#transcript img")).to_have_count(0)
    assert "cloud" not in page.evaluate("calls")
    el("#mic").click()
    expect(el("#notice")).to_contain_text("permission denied")
    el("#notice button").click()
    # Two hands-free turns, followed by a spoken stop. A declined camera action cannot retry.
    page.evaluate("speech.push('Check battery','Open camera','Stop listening')")
    el("#handsfree").click()
    expect(el("#handsfree")).to_be_visible(timeout=12000)
    assert page.evaluate("voiced.map(x=>x.text)") == ["Battery is at 78%.", "Cancelled."]
    assert page.evaluate("actionArgs.map(x=>x.kind)") == ["camera"]
    expect(el("#transcript")).not_to_contain_text("Stop listening")
    el("#new").click()
    el("[data-tab=chats]").click()
    el("#search").fill("gravity")
    el("#history button").first.click()
    expect(el("#transcript")).to_contain_text("Local answer")
    el("[data-tab=memory]").click()
    expect(el("#facts p")).to_have_text("my name is Abhi")
    el("#facts button").first.click()
    el("#options button").click()
    expect(el("#facts")).to_contain_text("No saved notes")
    el("[data-tab=settings]").click()
    expect(el("#cloud")).to_be_disabled()
    el("#provider").click()
    expect(el("#cloud")).to_be_enabled()
    el("#cloud").check()
    el("[data-tab=home]").click()
    el("#prompt").fill("Do not upload me")
    el("#send").click()
    expect(el("#prompt")).to_have_value("Do not upload me")
    expect(el("#transcript")).not_to_contain_text("Do not upload me")
    assert page.evaluate("calls.filter(c => c === 'cloud').length") == 1
    el("[data-tab=settings]").click()
    el("#cloud").uncheck()
    el("#sync").click()
    expect(el("#notice")).to_contain_text("Synced")
    el("[data-tab=memory]").click()
    expect(el("#facts")).to_contain_text("PC note")
    el("[data-tab=home]").click()
    el("#new").click()
    el("#attach").click()
    el("#options button").first.click()
    expect(el("#preview")).to_be_visible()
    el("#prompt").fill("Read this screenshot")
    el("#send").click()
    expect(el("#prompt")).to_have_value("Read this screenshot")
    assert page.evaluate("cloudArgs.length") == 2
    assert page.evaluate("cloudArgs[1].image") == "aW1hZ2U="
    assert page.evaluate("cloudArgs[1].history.length") == 0
    assert "aW1hZ2U=" not in page.evaluate("localStorage.sample")
    el("[data-tab=settings]").click()
    el("#erase").click()
    el("#options button").click()
    el("[data-tab=home]").click()
    expect(el("#welcome")).to_be_visible()
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        run(browser)
        browser.close()
        print("HUD checks passed")
