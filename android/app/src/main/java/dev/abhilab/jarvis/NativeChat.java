package dev.abhilab.jarvis;

import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import java.text.DateFormat;
import java.util.Date;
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
    private final Button send, mic, stop, fresh, retry, options;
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
        page.addView(label("ON DEVICE   /   LOCAL CHAT",12,0xff83eaff));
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
        input.setTextColor(Color.WHITE);
        input.setHintTextColor(0xffa5bcd5);
        input.setPadding(dp(16),dp(10),dp(16),dp(10));
        input.setMinimumHeight(dp(50));
        GradientDrawable border = new GradientDrawable();
        border.setCornerRadius(dp(19));
        border.setColor(0xff101f33);
        border.setStroke(dp(1),0xff365a7d);
        input.setBackground(border);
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
        options = control(bar,"Menu",this::menu);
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
        b.setMinWidth(dp(54));
        b.setMinimumWidth(dp(54));
        b.setTextSize(14);
        b.setPadding(dp(8),0,dp(8),0);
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
        options.setEnabled(loaded && idle);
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
        if (messages == null || messages.length() == 0) {
            transcript.addView(new LocalDial(app),new LinearLayout.LayoutParams(-1,dp(206)));
            TextView title = label("How can I help?",26,Color.WHITE);
            title.setGravity(Gravity.CENTER);
            transcript.addView(title);
            TextView tips = label("Ask a question, save a memory or set a timer.",14,0xffa6bfd4);
            tips.setGravity(Gravity.CENTER);
            transcript.addView(tips);
        }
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
        if (messages.length()>0) scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }
    private void save() {
        try { call("save",new JSONObject().put("state",state)); }
        catch (JSONException e) { status.setText("Couldn’t save this change."); }
    }

    private void menu() {
        String lang = state.optString("lang","en");
        String[] labels = {"Chats", "Saved memories", "Voice language · " + ("hi".equals(lang) ? "हिन्दी" : "English"),
                "Recognition service", "Clear chats and memory", "About local chat"};
        new AlertDialog.Builder(app).setTitle("Local chat").setItems(labels,(dialog,index) -> {
            switch (index) {
                case 0: browse(false); break;
                case 1: browse(true); break;
                case 2:
                    new AlertDialog.Builder(app).setTitle("Voice language")
                            .setItems(new String[]{"English","हिन्दी"}, (d,i) -> setting("lang",i==0 ? "en" : "hi")).show();
                    break;
                case 3:
                    new AlertDialog.Builder(app).setTitle("Recognition service")
                            .setMessage("Android’s system recognizer may send audio online when on-device recognition is unavailable.")
                            .setPositiveButton("Allow system",(d,i) -> setting("system",true))
                            .setNegativeButton("On-device only",(d,i) -> setting("system",false)).show();
                    break;
                case 4:
                    new AlertDialog.Builder(app).setTitle("Clear local history?")
                            .setMessage("Delete all chats and notes on this phone? Synced copies stay on the PC.")
                            .setNegativeButton("Cancel",null).setPositiveButton("Delete",(d,i) -> {
                                state.remove("chats"); state.remove("memories"); state.remove("active");
                                try { state.put("chats",new JSONArray()).put("memories",new JSONArray()); }
                                catch (JSONException e) { return; }
                                chat=null; inputClear(); render(); save();
                            }).show();
                    break;
                case 5:
                    new AlertDialog.Builder(app).setTitle("Local chat")
                            .setMessage("Use local AI, tap a reply to hear it, or try Open Camera. Update Android System WebView and tap Retry HUD for the full interface, including pairing and visual questions.")
                            .setPositiveButton("Close",null).setNeutralButton("Licenses",(d,i) -> call("license",new JSONObject())).show();
                    break;
            }
        }).setNegativeButton("Close",null).show();
    }

    private void setting(String name,Object value) {
        try { state.put(name,value); save(); }
        catch (JSONException e) { status.setText("Couldn’t change this preference."); }
    }

    private void browse(boolean notes) {
        JSONArray items=state.optJSONArray(notes ? "memories" : "chats");
        if (items==null || items.length()==0) {
            status.setText(notes ? "No memories saved." : "No chats saved.");
            return;
        }
        String[] titles = new String[items.length()];
        for (int i=0; i<items.length(); i++) {
            JSONObject item=items.optJSONObject(i);
            JSONArray list=item.optJSONArray("messages");
            String title=notes ? item.optString("text") : list!=null && list.length()>0 ?
                    list.optJSONObject(0).optString("text") : "New chat";
            titles[i]=title.length()>90 ? title.substring(0,90)+"…" : title;
        }
        new AlertDialog.Builder(app).setTitle(notes ? "Saved memories" : "Chats")
                .setItems(titles,(d,index) -> {
                    JSONObject item=items.optJSONObject(index);
                    AlertDialog.Builder confirm = new AlertDialog.Builder(app)
                            .setMessage(notes ? item.optString("text") : titles[index])
                            .setNegativeButton("Cancel",null)
                            .setNeutralButton(notes ? "Forget" : "Delete", (box,which) -> {
                                items.remove(index);
                                if (!notes && item==chat) {
                                    chat=null; state.remove("active"); render();
                                }
                                save();
                            });
                    if (!notes) confirm.setPositiveButton("Open",(box,which) -> {
                        chat=item;
                        items.remove(index);
                        JSONArray ordered = new JSONArray().put(item);
                        for (int j=0; j<items.length(); j++) ordered.put(items.opt(j));
                        try { state.put("chats",ordered).put("active",chat.getString("id")); }
                        catch (JSONException bad) { return; }
                        inputClear(); render(); save();
                    });
                    confirm.show();
                }).setNegativeButton("Close",null).show();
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
            JSONObject action = PhoneCommands.match(text);
            if (action != null) {
                call("action",action);
            } else if (q.equals("time") || q.equals("what time is it") || q.equals("समय बताओ")) {
                reply(DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date()));
            } else if (q.equals("date") || q.equals("today's date") || q.equals("आज की तारीख")) {
                reply(DateFormat.getDateInstance(DateFormat.FULL).format(new Date()));
            } else if (q.matches("(check |show )?battery( level)?|बैटरी बताओ")) {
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
                case "license":
                    new AlertDialog.Builder(app).setTitle("Open-source notices").setMessage(String.valueOf(result))
                        .setPositiveButton("Close",null).show();
                    break;
                case "listen": input.setText(String.valueOf(result)); submit(); break;
                case "action": case "local": case "battery": reply(String.valueOf(result)); break;
                case "save": status.setText("Saved on device"); break;
                default: break;
            }
        } catch (JSONException e) { status.setText("Couldn’t read local chat data."); }
    }
}
