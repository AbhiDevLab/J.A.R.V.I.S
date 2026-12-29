package dev.abhilab.jarvis.smoke;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebView;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Run on a clean development emulator with the matching SDK-build preview signature. */
public final class Smoke extends Instrumentation {
    private WebView browser;
    private boolean quick;

    @Override public void onCreate(Bundle options) {
        quick = options != null && "true".equals(options.getString("quick"));
        start();
    }
    private WebView locate(View v) {
        if (v instanceof WebView) return (WebView)v;
        if (v instanceof ViewGroup) {
            ViewGroup group = (ViewGroup)v;
            for (int i=0; i<group.getChildCount(); i++) {
                WebView found = locate(group.getChildAt(i));
                if (found != null) return found;
            }
        }
        return null;
    }
    private String js(String script) throws Exception {
        CountDownLatch latch = new CountDownLatch(1);
        AtomicReference<String> out = new AtomicReference<>();
        runOnMainSync(() -> browser.evaluateJavascript(script, v -> { out.set(v); latch.countDown(); }));
        if (!latch.await(90, TimeUnit.SECONDS)) throw new AssertionError("WebView timeout");
        return out.get();
    }
    private void expect(String condition, int seconds) throws Exception {
        long deadline = SystemClock.elapsedRealtime() + 1000L * seconds;
        do {
            if ("true".equals(js("!!(" + condition + ")"))) return;
            Thread.sleep(1500);
        } while (SystemClock.elapsedRealtime() < deadline);
        throw new AssertionError(condition + " failed. Page " + js("document.title") +
                " / " + js("document.getElementById('feedback')?.innerText") +
                " / " + js("document.getElementById('notice')?.innerText"));
    }
    private void progress(String label) {
        Bundle status = new Bundle();
        status.putString("step",label);
        sendStatus(1,status);
    }
    private void ask(String prompt) throws Exception {
        js("$('prompt').value='" + prompt + "'; resize(); $('send').click()");
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Intent i = new Intent().setClassName("dev.abhilab.jarvis", "dev.abhilab.jarvis.MainActivity")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            Activity activity = startActivitySync(i);
            runOnMainSync(() -> browser = locate(activity.getWindow().getDecorView()));
            if (browser == null) throw new AssertionError("WebView unavailable");
            expect("document.getElementById('mic') && !$('mic').disabled && typeof loaded !== 'undefined' && loaded",150);
            expect("!state.cloud && !$('prompt').disabled",10);
            progress("HUD and private storage ready");
            js("$('new').click()");
            ask("Check battery");
            expect("!busy && document.querySelector('.assistant p')?.innerText.includes('Battery')",90);
            progress("Battery query passed");
            ask("Remember that my name is Sam");
            expect("!busy && state.memories.some(m=>m.text==='my name is Sam')",90);
            js("location.reload()");
            expect("typeof loaded!=='undefined' && loaded && state.memories.some(m=>m.text==='my name is Sam')",120);
            ask("What is my name?");
            expect("!busy && active().messages.at(-1).text==='Your name is Sam.'",90);
            progress("Encrypted memory reload and recall passed");
            if (!quick) {
                js("$('new').click()");
                ask("What is the capital of France?");
                expect("!busy && active()?.messages.at(-1)?.role==='assistant'",900);
                expect("active().messages.at(-1).text.includes('Paris')",5);
                progress("Offline model answered Paris");
            }
            result.putString("result", "PASS");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable failure) {
            result.putString("failure", failure.toString());
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
