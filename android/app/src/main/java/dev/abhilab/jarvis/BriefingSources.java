package dev.abhilab.jarvis;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.*;
import java.time.format.DateTimeFormatter;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import javax.net.ssl.HttpsURLConnection;
import javax.xml.parsers.SAXParserFactory;
import org.json.*;
import org.xml.sax.*;
import org.xml.sax.helpers.DefaultHandler;

/** One public topic per request. No model, private history, provider credentials or arbitrary WebView URLs. */
final class BriefingSources {
    interface Reader { byte[] get(String url, int limit) throws Exception; }
    private final Reader reader;
    private final Set<HttpsURLConnection> inFlight = Collections.newSetFromMap(new ConcurrentHashMap<>());
    private final List<String> thumbnails = new ArrayList<>();
    private volatile boolean stopped;
    private static final String WIKI = "https://en.wikipedia.org";
    private static final String NEWS = "https://news.google.com";
    private static final int IMAGE_LIMIT = 290000;

    BriefingSources() { reader = this::read; }
    BriefingSources(Reader reader) { this.reader = reader; }

    void cancel() {
        stopped = true;
        // Mark queued work cancelled immediately. Disconnect active sockets off the UI thread.
        if (!inFlight.isEmpty()) new Thread(() -> {
            for (HttpsURLConnection h : inFlight) h.disconnect();
        }, "briefing-cancel").start();
    }

    static String encode(String value) throws Exception {
        return URLEncoder.encode(value, "UTF-8").replace("+","%20");
    }

    private static boolean safe(String address, String host, String prefix) {
        try {
            URI u = new URI(address);
            return address.length() <= 3000 && "https".equals(u.getScheme()) &&
                host.equals(u.getRawAuthority()) && u.getRawPath().startsWith(prefix) &&
                !u.getPath().contains("..") && !u.getPath().contains("\\");
        } catch (Exception e) { return false; }
    }

    static boolean source(String url) {
        return safe(url,"en.wikipedia.org","/wiki/") ||
            safe(url,"news.google.com","/rss/articles/") || safe(url,"news.google.com","/articles/");
    }

    private static boolean image(String url) {
        return safe(url,"upload.wikimedia.org","/wikipedia/") || safe(url,"thumb.wikimedia.org","/wikipedia/");
    }

    private byte[] read(String address, int limit) throws Exception {
        if (stopped || Thread.currentThread().isInterrupted()) throw new InterruptedIOException();
        if (!safe(address,"en.wikipedia.org","/w/api.php") &&
            !safe(address,"news.google.com","/rss/search") && !image(address)) throw new IOException();
        HttpsURLConnection http = (HttpsURLConnection)new URL(address).openConnection();
        inFlight.add(http);
        try {
            if (stopped) throw new InterruptedIOException();
            http.setInstanceFollowRedirects(false);
            http.setUseCaches(false);
            http.setConnectTimeout(5000);
            http.setReadTimeout(6500);
            http.setRequestProperty("User-Agent","JarvisAndroid/1.1 (https://github.com/AbhiDevLab/J.A.R.V.I.S)");
            if (http.getResponseCode() != 200 || http.getContentLengthLong() > limit) throw new IOException();
            try (InputStream in = http.getInputStream(); ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
                byte[] buf = new byte[8192];
                for (int n; (n = in.read(buf)) != -1;) {
                    if (stopped || bytes.size() + n > limit) throw new IOException();
                    bytes.write(buf,0,n);
                }
                return bytes.toByteArray();
            }
        } finally {
            inFlight.remove(http);
            http.disconnect();
        }
    }

    private static String compact(String text, int length) {
        text = text.replaceAll("\\s+", " ").trim();
        return text.length() <= length ? text : text.substring(0,length);
    }

    private static String wikiLink(String name) throws Exception {
        return WIKI + "/wiki/" + encode(name.replace(' ', '_'));
    }

    private JSONArray pages(String topic) throws Exception {
        String url = WIKI + "/w/api.php?action=query&format=json&formatversion=2&generator=search&gsrsearch=" +
            encode(topic) + "&gsrlimit=6&gsrnamespace=0&prop=extracts%7Cpageimages%7Cdescription" +
            "&exintro=1&explaintext=1&exlimit=6&exchars=2300&piprop=thumbnail%7Cname&pithumbsize=500&pilicense=any&pilimit=6";
        JSONObject data = new JSONObject(new String(reader.get(url,220000), StandardCharsets.UTF_8));
        JSONObject query = data.optJSONObject("query");
        JSONArray raw = query == null ? null : query.optJSONArray("pages");
        List<JSONObject> ordered = new ArrayList<>();
        if (raw != null) for (int i=0; i<raw.length(); ++i) ordered.add(raw.getJSONObject(i));
        ordered.sort(Comparator.comparingInt(p -> p.optInt("index",99)));
        JSONArray results = new JSONArray();
        for (JSONObject p : ordered) {
            String title = compact(p.optString("title"),150);
            if (title.isEmpty() || title.contains("(disambiguation)") || p.optInt("ns") != 0) continue;
            JSONObject page = new JSONObject().put("title",title).put("url",wikiLink(title))
                .put("description",compact(p.optString("description"),200))
                .put("extract",compact(p.optString("extract"),2300));
            JSONObject thumb = p.optJSONObject("thumbnail");
            if (thumb != null && image(thumb.optString("source")) && thumb.optInt("width") > 0 &&
                thumb.optInt("height") > 0 && thumb.optInt("width") <= 1200 && thumb.optInt("height") <= 1450 &&
                !thumbnails.contains(thumb.getString("source")) && thumbnails.size() < 4) {
                page.put("slot",thumbnails.size());
                thumbnails.add(thumb.getString("source"));
                if (p.has("pageimage")) page.put("credit",wikiLink("File:" + p.getString("pageimage")));
            }
            results.put(page);
        }
        return results;
    }

    // Only IDs from this specific search can resolve to a thumbnail.
    String preview(int slot) throws Exception {
        if (stopped || slot < 0 || slot >= thumbnails.size()) throw new IOException();
        byte[] b = reader.get(thumbnails.get(slot), IMAGE_LIMIT);
        String mime;
        if (b.length < 12 || b.length > IMAGE_LIMIT) throw new IOException();
        if ((b[0]&255)==255 && (b[1]&255)==216 && (b[2]&255)==255) mime="jpeg";
        else if ((b[0]&255)==137 && b[1]=='P' && b[2]=='N' && b[3]=='G') mime="png";
        else if (b[0]=='R' && b[1]=='I' && b[2]=='F' && b[3]=='F' &&
                b[8]=='W' && b[9]=='E' && b[10]=='B' && b[11]=='P') mime="webp";
        else throw new IOException();
        return "data:image/" + mime + ";base64," + Base64.getEncoder().encodeToString(b);
    }

    static JSONArray headlines(byte[] bytes, Instant now, String topic) throws Exception {
        String xml = new String(bytes, StandardCharsets.UTF_8);
        if (xml.contains("<!DOCTYPE") || xml.contains("<!ENTITY")) throw new IOException();
        List<JSONObject> recent = new ArrayList<>();
        Set<String> titles = new HashSet<>();
        SAXParserFactory factory = SAXParserFactory.newInstance();
        factory.setValidating(false);
        factory.newSAXParser().parse(new InputSource(new StringReader(xml)),new DefaultHandler(){
            Map<String,String> item;
            final StringBuilder value = new StringBuilder();
            @Override public InputSource resolveEntity(String p, String s) throws SAXException {
                throw new SAXException("External XML disabled");
            }
            @Override public void startElement(String uri,String name,String tag,Attributes attrs) {
                if (tag.equals("item")) item = new HashMap<>();
                value.setLength(0);
            }
            @Override public void characters(char[] chars, int start, int count) {
                if (item!=null && value.length()<3200) value.append(chars,start,count);
            }
            @Override public void endElement(String uri,String name,String tag) {
                if (item==null) return;
                if (!tag.equals("item")) {
                    if (Arrays.asList("title","link","pubDate","source").contains(tag)) item.put(tag,value.toString().trim());
                    return;
                }
                Map<String,String> current=item;
                item=null;
                try {
                    String link = current.get("link"), publisher = compact(current.get("source"),90);
                    if (!source(link) || !link.startsWith(NEWS+"/") || publisher.isEmpty()) return;
                    String title=compact(current.get("title"),300);
                    String suffix = " - " + publisher;
                    if (title.endsWith(suffix)) title = title.substring(0,title.length()-suffix.length());
                    if (publisher.startsWith("https://")) publisher = new URI(publisher).getHost();
                    if (topic.endsWith(" economy")) {
                        String location = topic.substring(0,topic.length()-8).toLowerCase(Locale.ROOT);
                        String lower = title.toLowerCase(Locale.ROOT);
                        if (!lower.contains(location) || !lower.matches(".*(gdp|econom|sales|industrial output|retail).*")) return;
                        // A capital can stand for a national government. Prefer evidence about
                        // the local economy over headlines about its foreign or national policy.
                        boolean local = lower.contains(location + " economy") ||
                            lower.contains(location + "’s econom") || lower.contains(location + "'s econom") ||
                            lower.contains("economy of " + location) || lower.contains(location + " gdp");
                        if (!local && !lower.matches(".*[0-9].*")) return;
                    }
                    ZonedDateTime date=ZonedDateTime.parse(current.get("pubDate"),DateTimeFormatter.RFC_1123_DATE_TIME);
                    long age=Duration.between(date.toInstant(),now).getSeconds();
                    if (age < -3600 || age > 30*86400 || title.isEmpty() || !titles.add(title)) return;
                    recent.add(new JSONObject().put("title",title).put("source",publisher).put("url",link)
                        .put("date",date.toLocalDate().toString()));
                } catch (Exception malformed) { /* Ignore individual incomplete entries. */ }
            }
        });
        recent.sort((a,b)->b.optString("date").compareTo(a.optString("date")));
        return new JSONArray(recent.subList(0, Math.min(5,recent.size())));
    }

    JSONObject lookup(String topic, String kind) throws Exception {
        topic=compact(topic,120);
        if (stopped || topic.isEmpty() || !Arrays.asList("images","topic","news").contains(kind)) throw new IOException();
        JSONObject result=new JSONObject().put("pages",new JSONArray()).put("news",new JSONArray());
        boolean anyService=false;
        if ("news".equals(kind)) {
            String q = topic + " when:30d";
            if (topic.endsWith(" economy")) {
                String place = topic.substring(0,topic.length()-8);
                q = "intitle:\"" + place.replace("\"","") + "\" intitle:economy OR intitle:GDP when:30d";
            }
            try {
                String rss=NEWS+"/rss/search?q="+encode(q)+"&hl=en-US&gl=US&ceid=US:en";
                result.put("news",headlines(reader.get(rss,850000),Instant.now(),topic));
                anyService=true;
            } catch (Exception ignore) { /* Background is distinct from live reports. */ }
        }
        if (!stopped) try {
            result.put("pages",pages(topic));
            anyService=true;
        } catch (Exception ignore) { /* News can still be useful by itself. */ }
        if (stopped || !anyService) throw new IOException();
        return result;
    }
}
