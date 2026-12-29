package dev.abhilab.jarvis;

import android.app.AlertDialog;
import android.content.*;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.BatteryManager;
import android.provider.*;
import java.util.*;

final class Actions {
    private final MainActivity activity;
    Actions(MainActivity activity) { this.activity = activity; }

    String battery() {
        BatteryManager m = (BatteryManager) activity.getSystemService(Context.BATTERY_SERVICE);
        int level = m.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
        return level >= 0 && level <= 100 ? "Battery is at " + level + "%."
                : "Battery status is unavailable on this device.";
    }

    private Intent findApp(String name) {
        Intent query = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        Intent match = null;
        for (ResolveInfo result : activity.getPackageManager().queryIntentActivities(query, 0)) {
            String label = result.loadLabel(activity.getPackageManager()).toString();
            if (!label.equalsIgnoreCase(name)) continue;
            if (match != null) return null;
            match = new Intent(query).setComponent(new ComponentName(result.activityInfo.packageName,
                    result.activityInfo.name));
        }
        return match;
    }

    void request(int id, String action, String value) {
        Intent intent;
        String preview;
        switch (action) {
            case "settings":
                intent = new Intent(Settings.ACTION_SETTINGS);
                preview = "Open Android settings";
                break;
            case "wifi":
                intent = new Intent(Settings.ACTION_WIFI_SETTINGS);
                preview = "Open Wi-Fi settings";
                break;
            case "camera":
                intent = new Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA);
                preview = "Open your camera";
                break;
            case "dial":
                if (!value.matches("\\+?[0-9 ()-]{3,24}")) { unavailable(id); return; }
                intent = new Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", value, null));
                preview = "Open the dialer with " + value;
                break;
            case "timer":
                int seconds = value.matches("[0-9]{1,5}") ? Integer.parseInt(value) : 0;
                if (seconds < 1 || seconds >= 86400) { unavailable(id); return; }
                intent = new Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH, seconds)
                        .putExtra(AlarmClock.EXTRA_MESSAGE, "JARVIS timer");
                preview = "Set a timer for " + seconds + " seconds";
                break;
            case "alarm":
                if (!value.matches("([01]?\\d|2[0-3]):[0-5]\\d")) { unavailable(id); return; }
                String[] clock = value.split(":");
                intent = new Intent(AlarmClock.ACTION_SET_ALARM)
                        .putExtra(AlarmClock.EXTRA_HOUR, Integer.parseInt(clock[0]))
                        .putExtra(AlarmClock.EXTRA_MINUTES, Integer.parseInt(clock[1]));
                preview = "Set an alarm for " + value;
                break;
            case "map":
                intent = new Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(value)));
                preview = "Look up this place in Maps\n" + value;
                break;
            case "web":
                intent = new Intent(Intent.ACTION_VIEW, Uri.parse("https://www.google.com/search?q=" + Uri.encode(value)));
                preview = "Search Google for\n" + value;
                break;
            case "app":
                intent = findApp(value);
                if (intent == null) { unavailable(id); return; }
                preview = "Open " + value + "\n" + intent.getComponent().getPackageName();
                break;
            default: unavailable(id); return;
        }
        new AlertDialog.Builder(activity).setTitle("Allow this action?").setMessage(preview)
            .setPositiveButton("Continue", (d, which) -> {
                try {
                    activity.startActivity(intent);
                    activity.answer(id, "Handed the request to Android. Check the opened app to finish.", null);
                } catch (RuntimeException e) { unavailable(id); }
            }).setNegativeButton("Cancel", (d, w) -> activity.answer(id, "Cancelled.", null))
            .setOnCancelListener(d -> activity.answer(id, "Cancelled.", null)).show();
    }

    private void unavailable(int id) {
        activity.answer(id, "", "No available app or unique match. Check the name, time or phone number.");
    }
}
