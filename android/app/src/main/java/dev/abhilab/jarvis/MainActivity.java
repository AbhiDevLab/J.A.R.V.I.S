package dev.abhilab.jarvis;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.text.InputType;
import android.util.Base64;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

public final class MainActivity extends Activity {
    private static final String ROOT = "https://appassets.androidplatform.net/";
    private static final int PAIR = 51, MODEL = 52, PICK = 53, PHOTO = 54;
    private WebView web;
    private FrameLayout frame;
    private NativeChat recovery;
    private boolean pageReady;
    private final ExecutorService research = Executors.newFixedThreadPool(3);
    private BriefingSources briefing;
    private int briefingId;
    private Voice voice;
    private Models models;
    private Actions actions;
    private Vault vault;
    private volatile boolean running;
    private volatile int localRequest;
    private int picker;
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final ExecutorService ai = Executors.newSingleThreadExecutor();

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        try {
            vault = new Vault(this);
        } catch (Exception e) {
            new AlertDialog.Builder(this).setTitle("Private storage unavailable")
                    .setMessage("Unlock your phone and reopen JARVIS. Your saved data has not been replaced.")
                    .setCancelable(false).setPositiveButton("Close", (d,w) -> finish()).show();
            return;
        }
        actions = new Actions(this);
        models = new Models(getApplicationContext());
        voice = new Voice(this);
        frame = new FrameLayout(this);
        frame.setBackgroundColor(Color.rgb(3,11,22));
        if (Build.VERSION.SDK_INT >= 30) {
            frame.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                        | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(frame);
        // Some WebView providers can abort the whole process before the renderer
        // callback runs. A durable startup marker keeps the next launch usable.
        SharedPreferences prefs = getPreferences(MODE_PRIVATE);
        if (prefs.getBoolean("native",false) || prefs.getBoolean("openingHud",false)
                || "dev.abhilab.jarvis.LOCAL".equals(getIntent().getAction())) {
            recover();
        } else {
            prefs.edit().putBoolean("openingHud",true).commit();
            try { openHud(); }
            catch (RuntimeException | LinkageError ex) { recover(); }
        }
    }

    private void openHud() {
        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(3,11,22));
        frame.addView(web, new FrameLayout.LayoutParams(-1, -1));
        WebSettings options = web.getSettings();
        options.setJavaScriptEnabled(true);
        options.setAllowContentAccess(false);
        options.setAllowFileAccess(false);
        options.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        options.setBlockNetworkLoads(true);
        options.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                if (view == web && !isDestroyed()) recover();
                return true;
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) frame.post(() -> {
                    if (web == view && !isDestroyed()) recover();
                });
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest r) {
                return !(ROOT + "index.html").equals(r.getUrl().toString());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest r) {
                String url = r.getUrl().toString();
                if (url.startsWith(ROOT)) {
                    String file = url.substring(ROOT.length());
                    if (file.matches("index\\.html|(?:ui|deck)\\.css|(?:app|brain|orb|brief|deck)\\.js")) {
                        String type = file.endsWith(".html") ? "text/html" :
                                file.endsWith(".css") ? "text/css" : "application/javascript";
                        try {
                            return new WebResourceResponse(type, "UTF-8", getAssets().open(file));
                        } catch (IOException ignored) {}
                    }
                }
                return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked",
                        Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
            }
        });
        web.addJavascriptInterface(new Bridge(), "Phone");
        web.loadUrl(ROOT + "index.html");
        frame.postDelayed(() -> {
            if (!pageReady && web != null && !isDestroyed() && !isFinishing()) recover();
        }, 25000);
    }

    private void recover() {
        if (recovery != null) return;
        WebView old = web;
        web = null;
        if (old != null) {
            frame.removeView(old);
            old.destroy();
        }
        closeBriefing();
        voice.stop();
        cancelLocal();
        getPreferences(MODE_PRIVATE).edit().remove("openingHud").putBoolean("native",true).apply();
        recovery = new NativeChat(this,frame);
        recovery.open();
    }
    void retryHud() {
        getPreferences(MODE_PRIVATE).edit().remove("openingHud").remove("native").commit();
        finish();
        startActivity(new Intent(this, MainActivity.class).setAction(Intent.ACTION_MAIN));
    }
    void nativeRequest(int id, String op, JSONObject args) {
        try { dispatch(id,op,args); }
        catch (Exception e) { answer(id,"","Couldn’t complete this request."); }
    }

    private final class Bridge {
        @JavascriptInterface public void send(String json) {
            if (json == null || json.length() > 8000000) return;
            runOnUiThread(() -> {
                if (web == null || !(ROOT + "index.html").equals(web.getUrl())) return;
                int id = 0;
                try {
                    JSONObject message = new JSONObject(json);
                    id = message.getInt("id");
                    String op = message.getString("op");
                    if ("ready".equals(op)) {
                        pageReady = true;
                        getPreferences(MODE_PRIVATE).edit().remove("openingHud").apply();
                        answer(id,true,null);
                        return;
                    }
                    if (!running && !op.equals("save") && !op.equals("stop") && !op.equals("load")) {
                        answer(id, "", "Return to JARVIS to continue.");
                        return;
                    }
                    dispatch(id, op, message.getJSONObject("args"));
                } catch (Exception e) { answer(id, "", "Couldn’t complete this request."); }
            });
        }
    }

    void event(String type, Object value) {
        runOnUiThread(() -> {
            if (web == null || isFinishing()) return;
            try {
                JSONObject payload = new JSONObject().put("type", type).put("value", value);
                String data = Base64.encodeToString(payload.toString().getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP);
                web.evaluateJavascript("window.receive && window.receive('" + data + "')", null);
            } catch (JSONException ignored) {}
        });
    }

    void answer(int id, Object value, String error) {
        if (id < 0) {
            runOnUiThread(() -> {
                if (recovery != null && !isDestroyed() && !isFinishing()) recovery.answer(id,value,error);
            });
            return;
        }
        try {
            event("answer", new JSONObject().put("id", id).put("value", value).put("error", error));
        } catch (JSONException ignored) {}
    }

    private void task(ExecutorService executor, int id, String error, Callable<Object> work) {
        executor.execute(() -> {
            try { answer(id, work.call(), null); }
            catch (Exception | LinkageError e) { answer(id, "", error); }
        });
    }

    private JSONObject status() throws Exception {
        JSONObject config = vault.read("provider");
        String provider = config.has("provider") ? Network.PROVIDERS[config.getInt("provider")] : "";
        return new JSONObject().put("briefings",getPreferences(MODE_PRIVATE).getBoolean("briefings",false))
                .put("large", models.large.isFile()).put("provider", provider)
                .put("model", config.optString("model")).put("pc", vault.read("desktop").optString("ip"));
    }

    private void dispatch(int id, String op, JSONObject args) throws Exception {
        String text = args.optString("text");
        switch (op) {
            case "load":
                task(io,id,"Cannot open private storage. Restart the app to try again.",
                        () -> status().put("state", vault.read("state")));
                break;
            case "status": task(io,id,"Couldn’t read preferences.", this::status); break;
            case "save":
                task(io,id,"Storage failed. Free some space and retry before closing.", () -> {
                    vault.write("state", args.getJSONObject("state")); return true;
                });
                break;
            case "local":
                localRequest = id;
                task(ai,id,"Local model unavailable. Check free storage and try again.", () -> {
                    StringBuilder context = new StringBuilder();
                    JSONArray messages = args.getJSONArray("history");
                    for (int i = Math.max(0, messages.length()-6); i < messages.length(); i++) {
                        JSONObject turn = messages.getJSONObject(i);
                        String role = turn.optString("role").equals("user") ? "user" : "assistant";
                        context.append(LocalModel.turn(role, turn.getString("text")));
                    }
                    File weights = models.active();
                    if (localRequest != id) throw new InterruptedException();
                    return LocalModel.reply(weights, context.toString(), args.optString("facts"), text);
                });
                break;
            case "briefings":
                if (!args.optBoolean("enabled")) {
                    closeBriefing();
                    getPreferences(MODE_PRIVATE).edit().putBoolean("briefings",false).apply();
                    answer(id,false,null);
                } else {
                    confirm(id,"Enable online briefings?",
                            "Send subjects from topic and image requests (including “Who is…” and “Explain…”) to Wikipedia and retrieve Wikimedia previews. Current topics also go to Google News. No notes, chat history or photos are included. Turn this off in Settings.", () -> {
                                getPreferences(MODE_PRIVATE).edit().putBoolean("briefings",true).apply();
                                answer(id,true,null);
                            });
                }
                break;
            case "lookup": {
                if (!getPreferences(MODE_PRIVATE).getBoolean("briefings",false)) {
                    answer(id,"","Enable online briefings first."); break;
                }
                closeBriefing();
                BriefingSources current = new BriefingSources();
                briefing = current;
                briefingId = id;
                task(research,id,"Sources unavailable. Check your internet connection and try again.",
                        () -> current.lookup(text,args.getString("kind")).put("request",id));
                break;
            }
            case "releaseBriefing":
                if (args.optInt("request") == briefingId) closeBriefing();
                answer(id,true,null);
                break;
            case "thumbnail": {
                BriefingSources current = briefing;
                if (current == null || args.optInt("request") != briefingId) { answer(id,"","Stopped"); break; }
                task(research,id,"Preview unavailable.",() -> current.preview(args.getInt("slot")));
                break;
            }
            case "source":
                if (!BriefingSources.source(text)) { answer(id,"","Invalid source."); break; }
                confirm(id,"Open in your browser?",Uri.parse(text).getHost() + "\n" + args.optString("title"), () -> {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(text)).addCategory(Intent.CATEGORY_BROWSABLE));
                        answer(id,true,null);
                    } catch (RuntimeException e) { answer(id,"","No browser is available."); }
                });
                break;
            case "stop":
                closeBriefing();
                voice.stop();
                cancelLocal();
                answer(id,true,null);
                break;
            case "listen": voice.listen(id, args.optString("lang"), args.optBoolean("system")); break;
            case "speak": voice.speak(id,text,args.optString("lang"),args.optDouble("rate",.96)); break;
            case "battery": answer(id,actions.battery(),null); break;
            case "action": actions.request(id,args.getString("kind"),text); break;
            case "pair": choose(id,PAIR,"*/*"); break;
            case "model": choose(id,MODEL,"*/*"); break;
            case "photo": choose(id,PHOTO,"image/*"); break;
            case "pick": choose(id,PICK,"image/*"); break;
            case "removeModel":
                task(ai,id,"Couldn’t remove the optional model.", () -> {
                    if (models.large.exists() && !models.large.delete()) throw new IOException();
                    return true;
                });
                break;
            case "provider": providerDialog(id); break;
            case "forgetProvider": vault.clear("provider"); answer(id,true,null); break;
            case "forgetPC": vault.clear("desktop"); answer(id,true,null); break;
            case "cloud":
                JSONObject config = vault.read("provider");
                String who = Network.PROVIDERS[config.getInt("provider")];
                confirm(id, "Send to " + who + "?", "Share this question and up to 8 recent messages"
                    + (args.optString("image").isEmpty() ? "" : " plus the selected photo")
                    + " with the selected provider? API charges may apply.", () ->
                    task(ai,id,"Provider unavailable. Check network, API key, model and image support.", () ->
                            Network.cloud(config, args.getJSONArray("history"), text, args.optString("image"))));
                break;
            case "desktop":
                JSONObject pair = vault.read("desktop");
                String prompt = args.optString("op").equals("sync")
                        ? "Exchange your recent conversations and explicit memories. The PC will retain its own copy. Deletions stay local."
                        : "Request desktop action: " + args.optString("action");
                confirm(id,"Connect to " + pair.getString("ip") + "?", prompt, () ->
                        task(io,id,"PC unavailable or request declined. Check the pairing and connection.",
                            () -> Network.desktop(pair, args)));
                break;
            case "license":
                task(io,id,"Notices unavailable.", () -> {
                    StringBuilder s = new StringBuilder();
                    for (String f : new String[]{"NOTICE.txt","llama.cpp.txt","Apache-2.0.txt"})
                        s.append(Network.read(getAssets().open("licenses/" + f), 40000)).append("\n");
                    return s.toString();
                });
                break;
            case "copy":
                ClipboardManager clip = (ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                clip.setPrimaryClip(ClipData.newPlainText("JARVIS", text));
                answer(id,true,null);
                break;
            default: answer(id, "", "Unknown request");
        }
    }

    private void confirm(int id, String title, String message, Runnable onYes) {
        new AlertDialog.Builder(this).setTitle(title).setMessage(message)
                .setPositiveButton("Continue",(d,w) -> onYes.run())
                .setNegativeButton("Cancel",(d,w) -> answer(id,"","Cancelled"))
                .setOnCancelListener(d -> answer(id,"","Cancelled")).show();
    }

    private void choose(int id, int code, String type) {
        if (picker != 0) { answer(id,"","Finish selecting the previous file."); return; }
        Intent intent = code == PHOTO ? new Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                : new Intent(Intent.ACTION_OPEN_DOCUMENT).setType(type).addCategory(Intent.CATEGORY_OPENABLE);
        picker = id;
        try { startActivityForResult(intent,code); }
        catch (RuntimeException e) { picker = 0; answer(id,"","No app can handle this request."); }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code,result,data);
        int id = picker;
        picker = 0;
        if (id == 0) return;
        if (result != RESULT_OK || data == null) { answer(id,"","Cancelled"); return; }
        Uri uri = data.getData();
        if (code != PHOTO && (uri == null || !"content".equals(uri.getScheme()))) {
            answer(id,"","Choose a file from Android’s file picker."); return;
        }
        if (code == PAIR) {
            io.execute(() -> {
                try {
                    JSONObject pair = new JSONObject(Network.read(getContentResolver().openInputStream(uri), 16000));
                    String target = Network.endpoint(pair);
                    runOnUiThread(() -> {
                        if (isFinishing() || isDestroyed()) return;
                        confirm(id, "Pair this PC?", target + "\nOnly use a file you generated on your computer.", () ->
                            task(io,id,"Couldn’t verify the PC. Regenerate the pairing file and try again.", () -> {
                                if (!Network.desktop(pair,new JSONObject().put("op","ping")).getBoolean("ok"))
                                    throw new IOException();
                                vault.write("desktop",pair);
                                return true;
                            }));
                    });
                } catch (Exception e) { answer(id,"","Invalid pairing file."); }
            });
        } else if (code == MODEL) {
            task(ai,id,"Expected the official Qwen2.5 0.5B Instruct Q4_K_M GGUF. Check the file and free space.", () -> {
                Models.install(getContentResolver().openInputStream(uri), models.large, Models.LARGE);
                return true;
            });
        } else {
            task(io,id,"Couldn’t read the photo.", () -> {
                Bitmap b;
                if (code == PHOTO) b = (Bitmap)data.getExtras().get("data");
                else b = ImageDecoder.decodeBitmap(ImageDecoder.createSource(getContentResolver(),uri), (d,info,src) -> {
                    int max = Math.max(info.getSize().getWidth(), info.getSize().getHeight());
                    d.setTargetSampleSize(Math.max(1,(max + 1023)/1024));
                    d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                });
                ByteArrayOutputStream jpeg = new ByteArrayOutputStream();
                if (!b.compress(Bitmap.CompressFormat.JPEG,82,jpeg)) throw new IOException();
                b.recycle();
                return Base64.encodeToString(jpeg.toByteArray(),Base64.NO_WRAP);
            });
        }
    }

    private void providerDialog(int id) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(48,16,48,16);
        Spinner provider = new Spinner(this);
        provider.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, Network.PROVIDERS));
        EditText model = new EditText(this), secret = new EditText(this);
        model.setHint("Exact model ID");
        model.setSingleLine(true);
        secret.setHint("API key");
        secret.setSingleLine(true);
        secret.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        secret.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        box.addView(provider); box.addView(model); box.addView(secret);
        new AlertDialog.Builder(this).setTitle("Optional cloud AI")
            .setMessage("Credentials are stored on this phone. Each cloud request needs confirmation.")
            .setView(box).setPositiveButton("Save", (d,w) -> {
                String name = model.getText().toString().trim(), key = secret.getText().toString().trim();
                if (name.isEmpty() || key.isEmpty()) { answer(id,"","Enter a model and API key."); return; }
                int index = provider.getSelectedItemPosition();
                task(io,id,"Couldn’t save the provider.", () -> {
                    vault.write("provider",new JSONObject().put("provider",index).put("model",name).put("key",key));
                    return true;
                });
            }).setNegativeButton("Cancel",(d,w) -> answer(id,"","Cancelled"))
            .setOnCancelListener(d -> answer(id,"","Cancelled")).show();
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        super.onRequestPermissionsResult(code,names,results);
        if (code == Voice.AUDIO && voice != null)
            voice.permission(results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED);
    }
    @Override protected void onResume() { super.onResume(); running = true; }
    @Override protected void onStop() {
        running = false;
        closeBriefing();
        if (voice != null) voice.stop();
        event("background",true);
        super.onStop();
    }
    @Override public void onBackPressed() {
        if (web == null) { super.onBackPressed(); return; }
        web.evaluateJavascript("window.goBack && window.goBack()", result -> {
            if (!"true".equals(result)) moveTaskToBack(true);
        });
    }
    private void closeBriefing() {
        BriefingSources old = briefing;
        briefing = null;
        briefingId = 0;
        if (old != null) old.cancel();
    }
    private void cancelLocal() {
        if (localRequest == 0) return;
        localRequest = 0;
        try { LocalModel.stop(); } catch (LinkageError ignored) {}
    }
    @Override protected void onDestroy() {
        cancelLocal();
        if (voice != null) voice.release();
        if (web != null) {
            web.removeJavascriptInterface("Phone");
            web.destroy();
            web = null;
        }
        closeBriefing();
        research.shutdown();
        io.shutdown();
        ai.shutdownNow();
        super.onDestroy();
    }
}
