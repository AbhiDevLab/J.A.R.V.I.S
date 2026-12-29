package dev.abhilab.jarvis;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import org.json.JSONObject;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** An app-private, atomic snapshot. Never place keys in WebView or backup storage. */
final class Vault {
    private final Context context;
    private final SecretKey key;
    Vault(Context context) throws Exception {
        this.context = context;
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        String alias = "jarvis.mobile.v1";
        if (!store.containsAlias(alias)) {
            KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            gen.init(new KeyGenParameterSpec.Builder(alias,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
            gen.generateKey();
        }
        key = (SecretKey)store.getKey(alias, null);
    }
    private AtomicFile file(String name) {
        return new AtomicFile(new File(context.getNoBackupFilesDir(), name + ".sealed"));
    }
    synchronized JSONObject read(String name) throws Exception {
        AtomicFile file = file(name);
        if (!file.getBaseFile().exists()) return new JSONObject();
        byte[] sealed = file.readFully();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, sealed, 0, 12));
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        byte[] json = cipher.doFinal(sealed, 12, sealed.length - 12);
        return new JSONObject(new String(json, StandardCharsets.UTF_8));
    }
    synchronized void write(String name, JSONObject object) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        byte[] encrypted = cipher.doFinal(object.toString().getBytes(StandardCharsets.UTF_8));
        AtomicFile file = file(name);
        FileOutputStream out = file.startWrite();
        try {
            out.write(cipher.getIV());
            out.write(encrypted);
            file.finishWrite(out);
        } catch (Exception e) {
            file.failWrite(out);
            throw e;
        }
    }
    synchronized void clear(String name) { file(name).delete(); }
}
