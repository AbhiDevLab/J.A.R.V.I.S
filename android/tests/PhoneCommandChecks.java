package dev.abhilab.jarvis;

import org.json.JSONObject;

/** Exercise the native command parser without dispatching any intent. */
public final class PhoneCommandChecks {
    private static void expect(String input, String kind, String value) throws Exception {
        JSONObject request = PhoneCommands.match(input);
        if (request == null || !kind.equals(request.getString("kind")) || !value.equals(request.getString("text")))
            throw new AssertionError(input + " -> " + request);
    }
    public static void main(String[] args) throws Exception {
        expect("Hey Jarvis, set a timer for 5 minutes.", "timer", "300");
        expect("Set an alarm for 7:05 pm", "alarm", "19:05");
        expect("Set an alarm for 12:00 am", "alarm", "0:00");
        expect("Open Wi-Fi settings", "wifi", "");
        expect("Open Camera", "camera", "");
        expect("कैमरा खोलो।", "camera", "");
        expect("call +919876543210", "dial", "+919876543210");
        expect("navigate to Delhi", "map", "delhi");
        expect("Open Calculator", "app", "calculator");
        expect("Search the web for test", "web", "test");
        for (String prompt : new String[]{"What is my name?", "How do I open Maps?",
                "open file:///etc", "dial 000*123#", "open Camera; message someone",
                "Remember that I like to open Camera"}) {
            if (PhoneCommands.match(prompt) != null) throw new AssertionError(prompt);
        }
        System.out.println("Native command checks passed (16 cases)");
    }
}
