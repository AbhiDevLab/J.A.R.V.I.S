package dev.abhilab.jarvis;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import java.util.ArrayList;
import java.util.Locale;

final class Voice {
    private final MainActivity app;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private SpeechRecognizer recognizer;
    private TextToSpeech tts;
    private boolean ready;
    private int listenId, speakId;
    private String language;
    private boolean allowSystem;
    static final int AUDIO = 42;

    Voice(MainActivity app) {
        this.app = app;
        tts = new TextToSpeech(app, status -> {
            ready = status == TextToSpeech.SUCCESS;
            if (!ready) return;
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override public void onStart(String id) {}
                @Override public void onDone(String id) { endSpeech(id, null); }
                @Override public void onError(String id) { endSpeech(id, "Speech output unavailable."); }
            });
        });
    }

    void speak(int id, String text, String lang, double rate) {
        stop();
        speakId = id;
        Locale locale = lang.equals("hi") ? Locale.forLanguageTag("hi-IN") : Locale.UK;
        if (!ready || tts.setLanguage(locale) < 0) {
            endSpeech("" + id, "Install a speech voice for this language in Android settings.");
            return;
        }
        // Never select a voice that requires the network.
        if (tts.getVoice() == null || tts.getVoice().isNetworkConnectionRequired()) {
            android.speech.tts.Voice found = null;
            if (tts.getVoices() != null) {
                for (android.speech.tts.Voice v : tts.getVoices()) {
                    if (!v.isNetworkConnectionRequired() && locale.getLanguage().equals(v.getLocale().getLanguage())) {
                        found = v;
                        break;
                    }
                }
            }
            if (found == null || tts.setVoice(found) == TextToSpeech.ERROR) {
                endSpeech("" + id, "No offline voice is installed for this language.");
                return;
            }
        }
        tts.setSpeechRate((float)Math.min(1.35, Math.max(.7, rate)));
        String spoken = text.substring(0, Math.min(TextToSpeech.getMaxSpeechInputLength(), text.length()));
        if (tts.speak(spoken, TextToSpeech.QUEUE_FLUSH, null, "" + id) == TextToSpeech.ERROR)
            endSpeech("" + id, "Speech output failed.");
        ui.postDelayed(() -> endSpeech("" + id, "Speech timed out."), 180000);
    }

    private void endSpeech(String id, String error) {
        ui.post(() -> {
            if (!id.equals("" + speakId)) return;
            int done = speakId;
            speakId = 0;
            app.answer(done, "", error);
        });
    }

    void listen(int id, String lang, boolean system) {
        stop();
        listenId = id;
        language = lang;
        allowSystem = system;
        if (app.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            app.requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, AUDIO);
        } else start();
    }

    void permission(boolean granted) {
        if (listenId == 0) return;
        if (granted) start();
        else finish("", "Allow microphone access in Android settings or type a message.");
    }

    private void start() {
        final int current = listenId;
        try {
            if (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(app)) {
                recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(app);
            } else if (allowSystem && SpeechRecognizer.isRecognitionAvailable(app)) {
                recognizer = SpeechRecognizer.createSpeechRecognizer(app);
            } else {
                finish("", "No on-device recognizer. Install speech services or allow system recognition in Settings.");
                return;
            }
            Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE, language.equals("hi") ? "hi-IN" : "en-IN")
                    .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, !allowSystem)
                    .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            recognizer.setRecognitionListener(new RecognitionListener() {
                public void onReadyForSpeech(Bundle b) {}
                public void onBeginningOfSpeech() {}
                private long lastMeter;
                public void onRmsChanged(float rms) {
                    long now = android.os.SystemClock.elapsedRealtime();
                    if (current == listenId && now - lastMeter > 75 && !Float.isNaN(rms)) {
                        lastMeter = now;
                        app.event("meter",Math.min(1.0, Math.max(0.0, (rms+2) / 13.0)));
                    }
                }
                public void onBufferReceived(byte[] bytes) {}
                public void onEndOfSpeech() {}
                public void onEvent(int event, Bundle b) {}
                private String first(Bundle b) {
                    ArrayList<String> lines = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    return lines == null || lines.isEmpty() ? "" : lines.get(0);
                }
                public void onPartialResults(Bundle b) {
                    if (listenId == current) app.event("partial", first(b));
                }
                public void onResults(Bundle b) {
                    if (listenId == current) finish(first(b), null);
                }
                public void onError(int code) {
                    if (listenId != current) return;
                    if (code == SpeechRecognizer.ERROR_NO_MATCH || code == SpeechRecognizer.ERROR_SPEECH_TIMEOUT)
                        finish("", null);
                    else finish("", "Recognition failed (" + code + "). Check your language pack and microphone.");
                }
            });
            recognizer.startListening(intent);
            ui.postDelayed(() -> { if (listenId == current) finish("", null); }, 30000);
        } catch (RuntimeException e) { finish("", "Couldn’t open speech recognition."); }
    }

    private void finish(String text, String error) {
        int id = listenId;
        listenId = 0;
        if (recognizer != null) {
            recognizer.destroy();
            recognizer = null;
        }
        if (id != 0) app.answer(id, text, error);
    }

    void stop() {
        if (speakId != 0) {
            tts.stop();
            app.answer(speakId, "", "Stopped");
            speakId = 0;
        }
        if (listenId != 0) finish("", "Stopped");
    }

    void release() {
        stop();
        tts.shutdown();
        ui.removeCallbacksAndMessages(null);
    }
}
