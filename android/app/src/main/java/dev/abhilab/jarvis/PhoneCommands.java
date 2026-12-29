package dev.abhilab.jarvis;

import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/** Limited native routing, used only on a directly entered or recognized request. */
final class PhoneCommands {
    private static final Pattern TIMER = Pattern.compile(
            "(?:set |start )?(?:a )?timer (?:for )?(\\d{1,5}) (seconds?|minutes?|hours?)");
    private static final Pattern ALARM = Pattern.compile(
            "(?:set )?(?:an? )?alarm (?:for |at )?(\\d{1,2})(?::(\\d\\d))?\\s*(am|pm)?");

    private static JSONObject action(String kind,String text) throws JSONException {
        return new JSONObject().put("kind",kind).put("text",text);
    }

    static JSONObject match(String query) throws JSONException {
        String q = query.trim().toLowerCase(Locale.ROOT).replaceFirst("^(hey )?jarvis[, ]+","")
                .replaceFirst("[.?!।]+$","");
        if (q.matches("open (the )?camera|कैमरा खोलो")) return action("camera","");
        if (q.matches("open (phone )?settings|सेटिंग खोलो")) return action("settings","");
        if (q.matches("open wi-?fi( settings)?")) return action("wifi","");
        Matcher m = TIMER.matcher(q);
        if (m.matches()) {
            int duration = Integer.parseInt(m.group(1));
            char units = m.group(2).charAt(0);
            int seconds = duration * (units=='h' ? 3600 : units=='m' ? 60 : 1);
            return action("timer",Integer.toString(seconds));
        }
        m = ALARM.matcher(q);
        if (m.matches()) {
            int hour = Integer.parseInt(m.group(1));
            if (m.group(3) != null) {
                if (hour < 1 || hour > 12) return action("alarm","");
                hour = hour % 12 + ("pm".equals(m.group(3)) ? 12 : 0);
            }
            return action("alarm",hour + ":" + (m.group(2)==null ? "00" : m.group(2)));
        }
        if (q.matches("(dial|call) \\+?[0-9 ()-]{3,24}")) return action("dial",q.substring(5));
        if (q.matches("(navigate to|directions to|map) .+"))
            return action("map",q.replaceFirst("^(navigate to|directions to|map) ",""));
        if (q.matches("(search (the web )?for|google) .+"))
            return action("web",q.replaceFirst("^(search (the web )?for|google) ",""));
        if (q.matches("(open|launch) [\\p{L}\\p{N} .&+-]{1,52}"))
            return action("app",q.substring(q.indexOf(' ')+1));
        return null;
    }
}
