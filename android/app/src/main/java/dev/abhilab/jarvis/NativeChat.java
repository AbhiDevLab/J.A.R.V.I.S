package dev.abhilab.jarvis;

import android.graphics.Color;
import android.text.InputFilter;
import android.view.*;
import android.view.inputmethod.EditorInfo;
import android.widget.*;
import org.json.*;
import java.util.Locale;
import java.util.UUID;

/** A local-only recovery UI for a missing, stalled or crashed System WebView. */
final class NativeChat {
    private final MainActivity app;
    private final TextView status;
    private final EditText input;
    private final ScrollView scroll;
    private final LinearLayout transcript;
    private final Button send, mic, stop, fresh, retry;
    private JSONObject state, chat;
    private int sequence, request;
    private String operation = "";
    private boolean loaded;

    NativeChat(MainActivity activity, FrameLayout root) {
        app = activity;
        LinearLayout page = stack(true);
        page.setPadding(dp(18),dp(14),dp(18),dp(12));
        root.addView(page, new FrameLayout.LayoutParams(-1,-1));
        LinearLayout header = stack(false);
        header.setGravity(Gravity.CENTER_VERTICAL);
        page.addView(header);
        header.addView(label("J.A.R.V.I.S",19,0xff95eaff), new LinearLayout.LayoutParams(0,-2,1));
        fresh = control(header,"New",() -> {
            chat = null;
            inputClear();
            render();
        });
        retry = control(header,"Retry HUD",app::retryHud);
        page.addView(label("Local chat  ·  Update Android System WebView to restore the full interface.",13,0xff9cb5d0));
        scroll = new ScrollView(app);
        transcript = stack(true);
        scroll.addView(transcript);
        page.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        status = label("Opening private storage…",14,0xff92e7ff);
        page.addView(status);
        input = new EditText(app);
        input.setTag("prompt");
        input.setHint("Ask JARVIS…");
        input.setSingleLine();
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(1800)});
        input.setImeOptions(EditorInfo.IME_ACTION_SEND);
        input.setOnEditorActionListener((v,action,event) -> {
            if (action != EditorInfo.IME_ACTION_SEND) return false;
            submit();
            return true;
        });
        page.addView(input);
        LinearLayout bar = stack(false);
        bar.setGravity(Gravity.END);
        page.addView(bar);
        mic = control(bar,"Speak",() -> call("listen",voiceOptions()));
        mic.setTag("mic");
        stop = control(bar,"Stop",() -> {
            request = 0;
            call("stop",new JSONObject());
        });
        send = control(bar,"Send",this::submit);
        send.setTag("send");
        status.setTag("status");
        transcript.setTag("transcript");
        controls();
    }
    private int dp(int n) { return Math.round(n*app.getResources().getDisplayMetrics().density); }
    private LinearLayout stack(boolean vertical) {
        LinearLayout v = new LinearLayout(app);
        v.setOrientation(vertical ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        return v;
    }
    private Button control(LinearLayout parent,String name,Runnable onClick) {
        Button b = new Button(app);
        b.setText(name);
        b.setAllCaps(false);
        b.setTextColor(0xff99eaff);
        b.setOnClickListener(v -> onClick.run());
        parent.addView(b);
        return b;
    }
    private TextView label(String text,int size,int color) {
        TextView v = new TextView(app);
        v.setText(text);
        v.setTextSize(size);
        v.setTextColor(color);
        v.setPadding(0,dp(5),0,dp(5));
        return v;
    }
    private void inputClear() { input.setText(""); }
    private void controls() {
        boolean idle = request == 0;
        send.setEnabled(loaded && idle);
        mic.setEnabled(loaded && idle);
        fresh.setEnabled(loaded && idle);
        retry.setEnabled(idle);
        stop.setEnabled(!idle && ("local".equals(operation) || "speak".equals(operation) ||
                "listen".equals(operation)));
    }
    private JSONObject voiceOptions() {
        try {
            return new JSONObject().put("lang",state.optString("lang","en"))
                .put("system",state.optBoolean("system")).put("rate",state.optDouble("rate",.96));
        } catch (JSONException e) { return new JSONObject(); }
    }
    void open() { call("load",new JSONObject()); }
    private void call(String op,JSONObject args) {
        operation = op;
        request = --sequence;
        controls();
        status.setText(op.equals("local") ? "Thinking on device…" : op.equals("listen") ?
                "Listening…" : op.equals("speak") ? "Speaking…" : "Working…");
        app.nativeRequest(request,op,args);
    }
    private void render() {
        transcript.removeAllViews();
        JSONArray messages = chat == null ? new JSONArray() : chat.optJSONArray("messages");
        if (messages == null || messages.length() == 0)
            transcript.addView(label("How can I help?",26,Color.WHITE));
        if (messages == null) return;
        for (int i=0; i<messages.length(); i++) {
            JSONObject m = messages.optJSONObject(i);
            if (m == null) continue;
            boolean user = "user".equals(m.optString("role"));
            transcript.addView(label(user ? "YOU" : "JARVIS",12,user ? 0xffadbcd3 : 0xff76e5ff));
            String text = m.optString("text");
            TextView line = label(text,17,Color.WHITE);
            if (!user) {
                line.setContentDescription(text + ". Tap to listen.");
                line.setOnClickListener(v -> {
                    if (request != 0) return;
                    try { call("speak",voiceOptions().put("text",text)); }
                    catch (JSONException ignored) {}
                });
            }
            transcript.addView(line);
        }
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }
    private static String id() { return UUID.randomUUID().toString(); }
    private void message(String role,String value) throws JSONException {
        JSONArray messages = chat.getJSONArray("messages");
        messages.put(new JSONObject().put("role",role).put("text",value).put("id",id())
                .put("time",System.currentTimeMillis()));
        while (messages.length()>100) messages.remove(0);
    }
    private void reply(String value) throws JSONException {
        message("assistant",value);
        render();
        call("save",new JSONObject().put("state",state));
    }
    private void submit() {
        String text = input.getText().toString().trim();
        if (!loaded || request != 0 || text.isEmpty()) return;
        try {
            if (chat == null) {
                chat = new JSONObject().put("id",id()).put("messages",new JSONArray());
                JSONArray chats = new JSONArray().put(chat);
                JSONArray old = state.getJSONArray("chats");
                for (int i=0;i<Math.min(39,old.length());i++) chats.put(old.get(i));
                state.put("chats",chats).put("active",chat.getString("id"));
            }
            JSONArray messages = chat.getJSONArray("messages"), history = new JSONArray();
            for (int i=Math.max(0,messages.length()-6);i<messages.length();i++) history.put(messages.get(i));
            message("user",text);
            inputClear();
            render();
            String q = text.toLowerCase(Locale.ROOT).replaceAll("[?.!]+$","").trim();
            JSONArray notes = state.getJSONArray("memories");
            if (q.matches("(check |show )?battery( level)?")) {
                call("battery",new JSONObject());
            } else if (q.startsWith("remember ")) {
                String note = text.replaceFirst("(?i)^remember (that )?","").trim();
                if (notes.length() >= 100 || note.length() > 500 || note.isEmpty()) {
                    reply("No note saved. Check its length and your memory capacity.");
                    return;
                }
                state.put("memories",new JSONArray().put(new JSONObject().put("id",id()).put("text",note)));
                JSONArray updated = state.getJSONArray("memories");
                for (int i=0;i<notes.length();i++) updated.put(notes.get(i));
                reply("I’ll remember that.");
            } else if (q.equals("what is my name") || q.equals("what's my name")) {
                for (int i=0;i<notes.length();i++) {
                    String fact = notes.getJSONObject(i).optString("text");
                    if (fact.toLowerCase(Locale.ROOT).startsWith("my name is ")) {
                        reply("Your name is " + fact.substring(11) + ".");
                        return;
                    }
                }
                reply("Try saying Remember that my name is Sam.");
            } else {
                call("local",new JSONObject().put("text",text).put("history",history));
            }
        } catch (JSONException e) { status.setText("Couldn’t save this message."); }
    }
    void answer(int id,Object result,String error) {
        if (request != id) return;
        request = 0;
        controls();
        status.setText("");
        if (error != null) {
            status.setText(error);
            return;
        }
        try {
            switch (operation) {
                case "load":
                    state = ((JSONObject)result).getJSONObject("state");
                    if (!state.has("chats")) state.put("chats",new JSONArray());
                    if (!state.has("memories")) state.put("memories",new JSONArray());
                    JSONArray chats = state.getJSONArray("chats");
                    for (int i=0;i<chats.length();i++)
                        if (state.optString("active").equals(chats.getJSONObject(i).optString("id")))
                            chat = chats.getJSONObject(i);
                    loaded = true;
                    controls();
                    render();
                    break;
                case "listen": input.setText(String.valueOf(result)); submit(); break;
                case "local": case "battery": reply(String.valueOf(result)); break;
                case "save": status.setText("Saved on device"); break;
                default: break;
            }
        } catch (JSONException e) { status.setText("Couldn’t read local chat data."); }
    }
}
