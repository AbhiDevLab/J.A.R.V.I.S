package dev.abhilab.jarvis;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** No network, files or mobile permissions needed. Exercise parsing and trust boundaries on the host. */
public final class BriefingChecks {
    private static int count;
    private static void check(boolean ok, String reason) {
        if (!ok) throw new AssertionError(reason);
        count++;
    }
    interface Operation { void run() throws Exception; }
    private static void rejects(Operation op) throws Exception {
        try { op.run(); throw new AssertionError("Unexpected success"); }
        catch (IOException expected) { count++; }
    }
    private static byte[] bytes(String s) { return s.getBytes(StandardCharsets.UTF_8); }
    private static String item(String headline, String date, String link) {
        return "<item><title>"+headline+" - News</title><link>"+link+"</link><pubDate>"+date+
            " 09:00:00 GMT</pubDate><source>News</source></item>";
    }
    public static void main(String[] args) throws Exception {
        String article = "https://news.google.com/rss/articles/1";
        check(BriefingSources.source(article),"news click");
        check(BriefingSources.source("https://en.wikipedia.org/wiki/File%3AOne.jpg"),"file credit");
        for (String url : new String[]{"javascript:alert(1)","https://news.google.com.evil.org/articles/x",
                "https://en.wikipedia.org@elsewhere.com/wiki/Foo","https://en.wikipedia.org/wiki/%2E%2E/else",
                "http://en.wikipedia.org/wiki/A","https://en.wikipedia.org/w/api.php"})
            check(!BriefingSources.source(url),"unsafe source");
        String rss = "<rss><channel>" +
            item("Beijing’s economy grows 3%","28 Dec 2026",article) +
            item("Beijing’s economy grows 3%","28 Dec 2026",article) +
            item("Beijing GDP rises","29 Dec 2026",article) +
            item("Beijing economy from last year","1 Jan 2026",article) +
            item("Beijing GDP prediction","10 Jan 2027",article) +
            item("Beijing comments on national economy","29 Dec 2026",article) +
            item("Other city GDP rises","29 Dec 2026",article) +
            item("Beijing GDP","29 Dec 2026","https://bad.example/") +
            "</channel></rss>";
        Instant now = Instant.parse("2026-12-30T00:00:00Z");
        JSONArray reports = BriefingSources.headlines(bytes(rss),now,"Beijing economy");
        check(reports.length()==2,"exclude stale, future, duplicate, invalid and off-topic reports");
        check(reports.getJSONObject(0).getString("date").equals("2026-12-29"),"newest first");
        check(reports.getJSONObject(1).getString("title").equals("Beijing’s economy grows 3%"),"strip publisher");
        rejects(()->BriefingSources.headlines(bytes("<!DOCTYPE doc><rss/>"),now,"news"));

        String wiki = """
            {"query":{"pages":[
             {"title":"Other","index":2,"thumbnail":{"source":"https://other.example/other.jpg","width":400,"height":100}},
             {"title":"Foo & Bar","index":1,"extract":"Article","pageimage":"Image.jpg",
              "thumbnail":{"source":"https://upload.wikimedia.org/wikipedia/en/thumb/1/1.jpg","width":330,"height":120}},
             {"title":"Huge","index":3,"thumbnail":{"source":"https://upload.wikimedia.org/wikipedia/en/b.jpg","width":9000,"height":150}},
             {"title":"Ignore (disambiguation)","index":4}
            ]}}
            """;
        List<String> urls = new ArrayList<>();
        BriefingSources lookup = new BriefingSources((url,max)->{
            urls.add(url);
            if (url.startsWith("https://en.wikipedia.org/")) return bytes(wiki);
            if (url.startsWith("https://upload.wikimedia.org/")) return bytes("RIFF1234WEBP");
            throw new IOException();
        });
        JSONArray pages=lookup.lookup("Foo & Bar","images").getJSONArray("pages");
        check(urls.size()==1 && urls.get(0).contains("Foo%20%26%20Bar"),"terms encoded, no news for images");
        check(pages.length()==3,"ambiguity removed");
        JSONObject first=pages.getJSONObject(0);
        check(first.getString("title").equals("Foo & Bar"),"ranked by search");
        check(first.getString("credit").endsWith("/File%3AImage.jpg"),"source credit");
        check(!pages.getJSONObject(1).has("slot") && !pages.getJSONObject(2).has("slot"),"unsafe previews");
        check(lookup.preview(0).startsWith("data:image/webp;base64,"),"image content");
        rejects(()->lookup.preview(1));
        rejects(()->lookup.preview(-1));
        lookup.cancel();
        rejects(()->lookup.preview(0));
        rejects(()->lookup.lookup("Berlin","topic"));
        BriefingSources partial = new BriefingSources((url,max)-> {
            if (url.contains("news.google.com")) throw new IOException();
            return bytes(wiki);
        });
        JSONObject b = partial.lookup("Foo","news");
        check(b.getJSONArray("news").length()==0 && b.getJSONArray("pages").length()>0,"news outage keeps background");
        rejects(()->partial.preview(0)); // JSON is not an image.
        rejects(()->partial.lookup("Foo","action"));
        rejects(()->new BriefingSources((url,max)->bytes("{")).lookup("Foo","topic"));
        System.out.println("Briefing source checks passed ("+count+" cases)");
    }
}
