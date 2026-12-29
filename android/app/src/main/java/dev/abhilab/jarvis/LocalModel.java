package dev.abhilab.jarvis;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

final class LocalModel {
    static { System.loadLibrary("jarvis"); }
    static native void stop();
    private static native byte[] generate(byte[] file, byte[] prompt);

    static String turn(String role, String text) {
        return "<|im_start|>" + role + "\n" + text.replace("<|", "< |") + "<|im_end|>\n";
    }

    static synchronized String reply(File model, String history, String facts, String input) throws IOException {
        String prompt = turn("system", "You are JARVIS, a helpful personal assistant. Give a brief accurate answer."
                + (facts.isEmpty() ? "" : "\nUser notes: " + facts))
                + history + turn("user", input) + "<|im_start|>assistant\n";
        byte[] bytes = generate(model.getAbsolutePath().getBytes(StandardCharsets.UTF_8),
                prompt.getBytes(StandardCharsets.UTF_8));
        if (bytes == null || bytes.length == 0) throw new IOException("No local output");
        return new String(bytes, StandardCharsets.UTF_8).trim();
    }
}
