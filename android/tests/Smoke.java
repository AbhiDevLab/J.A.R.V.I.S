package dev.abhilab.jarvis.smoke;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebView;
import android.widget.TextView;
import android.widget.EditText;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Run on a clean development emulator with the matching SDK-build preview signature. */
public final class Smoke extends Instrumentation {
    private WebView browser;
    private boolean quick, local;

    @Override public void onCreate(Bundle options) {
        quick = options != null && "true".equals(options.getString("quick"));
        local = options != null && "true".equals(options.getString("local"));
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

    private Activity startApp(Intent intent) {
        return startActivitySync(new Intent(intent));
    }

    private static boolean contains(View view, String text) {
        if (view instanceof TextView && ((TextView)view).getText().toString().contains(text)) return true;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup)view;
            for (int i=0; i<group.getChildCount(); i++)
                if (contains(group.getChildAt(i),text)) return true;
        }
        return false;
    }
    private void waitNative(Activity activity,String expected,int seconds) throws Exception {
        long deadline = SystemClock.elapsedRealtime()+seconds*1000L;
        AtomicReference<String> last = new AtomicReference<>("");
        do {
            boolean[] ready = new boolean[1];
            runOnMainSync(() -> {
                View root = activity.getWindow().getDecorView();
                View send = root.findViewWithTag("send");
                TextView status = root.findViewWithTag("status");
                if (status != null) last.set(status.getText().toString());
                ready[0] = send != null && send.isEnabled() &&
                        (expected.isEmpty() || contains(root.findViewWithTag("transcript"),expected));
            });
            if (ready[0]) return;
            Thread.sleep(1800);
        } while (SystemClock.elapsedRealtime()<deadline);
        throw new AssertionError("Native chat timeout. " + last.get());
    }
    private void sendNative(Activity activity, String question) {
        runOnMainSync(() -> {
            View root = activity.getWindow().getDecorView();
            ((EditText)root.findViewWithTag("prompt")).setText(question);
            root.findViewWithTag("send").performClick();
        });
    }
    private void nativeTest(Activity activity, Intent intent) throws Exception {
        waitNative(activity,"",90);
        progress("Native recovery and storage ready");
        sendNative(activity,"Check battery");
        waitNative(activity,"Battery is",90);
        progress("Native battery query passed");
        sendNative(activity,"Remember that my name is Sam");
        waitNative(activity,"remember that.",90);
        Activity reopened = startApp(intent);
        waitNative(reopened,"remember that.",90);
        sendNative(reopened,"What is my name?");
        waitNative(reopened,"Your name is Sam.",90);
        progress("Native encrypted memory restart and recall passed");
        if (!quick) {
            runOnMainSync(() -> {
                ViewGroup group = reopened.findViewById(android.R.id.content);
                for (View t : group.getTouchables())
                    if (t instanceof android.widget.Button && "New".contentEquals(((TextView)t).getText()))
                        t.performClick();
            });
            sendNative(reopened,"What is the capital of France?");
            waitNative(reopened,"Paris",900);
            progress("Native offline model answered Paris");
        }
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Intent i = new Intent().setClassName("dev.abhilab.jarvis", "dev.abhilab.jarvis.MainActivity")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            if (local) i.setAction("dev.abhilab.jarvis.LOCAL");
            Activity activity = startApp(i);
            // Allow the real renderer watchdog to switch to the native UI if WebView stalls.
            if (!local) Thread.sleep(29000);
            runOnMainSync(() -> browser = locate(activity.getWindow().getDecorView()));
            if (browser == null) {
                nativeTest(activity,i);
                result.putString("result", "PASS (native recovery)");
                finish(Activity.RESULT_OK,result);
                return;
            }
            expect("document.getElementById('mic') && !$('mic').disabled && typeof loaded !== 'undefined' && loaded",150);
            expect("!state.cloud && !$('prompt').disabled",10);
            progress("HUD and private storage ready");
            js("$('new').click()");
            ask("Check battery");
            expect("!busy && document.querySelector('.assistant p')?.innerText.includes('Battery')",90);
            progress("Battery query passed");
            ask("Remember that my name is Sam");
            expect("!busy && state.memories.some(m=>m.text==='my name is Sam')",90);
            js("window.beforeReload=true;location.reload()");
            expect("!window.beforeReload && typeof loaded!=='undefined' && loaded && state.memories.some(m=>m.text==='my name is Sam')",120);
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
