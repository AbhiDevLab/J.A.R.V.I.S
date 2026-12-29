"""Exercise packaged assets in Chromium with an isolated, simulated Android bridge."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ASSETS = Path(__file__).resolve().parents[1] / "app/src/main/assets"
STUB = """
window.calls = [];
window.Phone = {send(raw) {
    const {op,id,args} = JSON.parse(raw);
    calls.push(op);
    let value = true, error = null;
    if (op === 'load') value = {state:JSON.parse(localStorage.getItem('sample')||'{}'),large:false};
    if (op === 'save') localStorage.setItem('sample',JSON.stringify(args.state));
    if (op === 'local') value = 'Local answer <img src=x> to ' + args.text;
    if (op === 'action') value = 'Cancelled.';
    if (op === 'battery') value = 'Battery is at 78%.';
    if (op === 'listen') error = 'Microphone permission denied';
    if (op === 'cloud') error = 'Cancelled';
    if (op === 'status') value = {large:false, provider:"Test", model:"fake"};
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
    el("#new").click()
    el("[data-tab=chats]").click()
    el("#search").fill("gravity")
    el("#history button").first.click()
    expect(el(".assistant p").last).to_contain_text("Local answer")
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
