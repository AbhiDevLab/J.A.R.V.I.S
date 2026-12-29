package dev.abhilab.jarvis;

import android.content.Context;
import java.io.*;
import java.security.MessageDigest;
import java.util.Locale;

final class Models {
    static final String BASE = "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d";
    static final String LARGE = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
    private final Context app;
    final File small, large;
    Models(Context app) {
        this.app = app;
        small = new File(app.getNoBackupFilesDir(), "smol-v1.gguf");
        large = new File(app.getNoBackupFilesDir(), "qwen-v1.gguf");
    }
    File active() throws Exception {
        if (large.isFile()) return large;
        if (!small.isFile()) install(app.getAssets().open("local.gguf"), small, BASE);
        return small;
    }
    static void install(InputStream input, File target, String hash) throws Exception {
        File part = new File(target.getPath() + ".part");
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            try (InputStream in = input; FileOutputStream out = new FileOutputStream(part)) {
                byte[] buffer = new byte[128 * 1024];
                long total = 0;
                int read;
                while ((read = in.read(buffer)) != -1) {
                    total += read;
                    if (total > 492000000) throw new IOException("Unexpected size");
                    md.update(buffer, 0, read);
                    out.write(buffer, 0, read);
                }
                out.getFD().sync();
            }
            StringBuilder actual = new StringBuilder();
            for (byte b : md.digest()) actual.append(String.format(Locale.ROOT, "%02x", b & 255));
            if (!hash.contentEquals(actual) || !part.renameTo(target)) throw new IOException("Invalid weights");
        } finally {
            part.delete();
        }
    }
}
