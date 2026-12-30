"use strict";
// Pure intent matching and presentation. Never pass a source title or an AI reply to Brain.route.
const Brief = (() => {
  const clean = s => s.trim().replace(/[’]/g,"'").replace(/\s+/g," ").replace(/[,.!?। ]+$/g,"");
  const prefix = /^(?:(?:thanks?|thank you|that's great|great|okay|alright)[, ]*(?:jarvis)?[.,! ]+)?(?:(?:hey |ok |okay )?(?:jarvis|j\.a\.r\.v\.i\.s\.?|जार्विस)[, !]+)?/i;
  const sensitive = /\b(my|mine|me|our|your|I|we|password|passcode|address|api key|secret|private|pin code|passphrase|credit card|bank account|otp|e-?mail|token|phone number|contacts?|calendar|memories|battery|time is it)\b|[@:/\\]|\d{7}/i;
  const reserved = /^(?:open|start|launch|dial|navigate|set|turn|remember|show my|call|text|delete|send|forget|go to|cancel|stop)\b/i;
  const normal = s => clean(s).toLowerCase().replace(/^(?:the |his |her |its )/,"");
  const plan = (kind,topic) => {
    topic = clean(topic).replace(/^(?:the |some )/i,"");
    if (!topic || topic.length>120 || sensitive.test(topic) || reserved.test(topic)) return null;
    return {kind,topic};
  };
  function interpret(input, previous, enabled) {
    const raw = clean(input);
    let q = raw.replace(prefix,"").replace(/^(?:please |can you |could you )/i,"");
    if (/^(?:that(?:'ll| will|s|'s) (?:be )?all|we're done|dismiss|go to sleep|stand down|good[ -]?bye)(?:[, .!]+(?:thanks?|thank you|jarvis|sir|for now))*$/i.test(q))
      return {kind:"dismiss"};
    if (/^(?:hey )?jarvis$/i.test(raw) || /^(?:are )?you (?:up|there|online|awake|around)(?:,? (?:my man|buddy|jarvis|sir))?$/i.test(q))
      return {kind:"greet"};
    q = q.replace(/^(?:now|next)[, ]+(?=(?:tell|show|what|who|pull|give|bring|find|brief|how|explain)\b)/i,"");
    let m;
    if (previous) {
      const selection = normal(q.replace(/^(?:now|next)[, ]+/i,"").replace(/^(?:(?:go |dig )?(?:deeper |further )?into |tell me (?:more )?about |what about |how about )/i,"")
        .replace(/,? please$/i,""));
      const index = /^(?:first|first one|one|1)$/.test(selection) ? 0 :
          /^(?:second|second one|two|2)$/.test(selection) ? 1 : -1;
      const choice = index>=0 ? previous.choices[index] : previous.choices.find(c =>
        [c.label,...(c.aliases||[])].some(s=>normal(s)===selection));
      if (choice) return plan(choice.kind,choice.topic);
      if (/^(?:show (?:me )?(?:more )?(?:pictures|images|photos)(?: of (?:him|her|it|them))?|more (?:images|photos|pictures))$/i.test(q))
        return plan("images",previous.subject);
      if (/^(?:tell me more|go (?:on|deeper)|continue|more|(?:who|what) (?:is|are) (?:he|she|it|they)|tell me about (?:him|her|it|them))$/i.test(q))
        return previous.rest.length && previous.kind!=="images" ? {kind:"continue"} : plan("topic",previous.subject);
    }
    if ((m=q.match(/^(?:(?:pull up|bring up|show(?: me)?|find(?: me)?|look up|get(?: me)?|display|search for) )?(?:some |the )?(?:images?|pictures?|photos?|visuals?|a photo|a picture|an image) (?:of|for|on) (.+)$/i)))
      return plan("images",m[1]);
    const request = q.replace(/^(?:tell me (?:more )?about|give me (?:a |an )?(?:briefing|update|overview) (?:on|of)|what do (?:we|you) know about|what(?:'s| is)|show me|brief me on|how is) /i,"").replace(/^the /i,"");
    if ((m=request.match(/^(?:(?:current|latest|recent|present) )?(?:economic (?:state|outlook|situation|conditions?)|state of the economy|economy) (?:of|in|for) (.+)$/i)) ||
        (m=request.match(/^(.+?)(?:'s)? (?:current )?economy(?: today| doing| right now)?$/i)))
      return plan("news",m[1]+" economy");
    if ((m=request.match(/^(?:(?:latest|recent|current|today's) (?:news|reports?|updates?|headlines?)|news|headlines)(?: about| on| from| for| in| of)? (.+)$/i)) ||
        (m=request.match(/^(?:current|latest|recent) (.+)$/i)) ||
        (m=request.match(/^(.+?) (?:today|right now|in the news)$/i)))
      return plan("news",m[1]);
    if ((m=q.match(/^(?:what do (?:we|you) know about|brief me on|give me (?:a |an )?(?:briefing|overview) (?:on|of)|pull up|look up|research|show me information (?:about|on)) (.+)$/i)))
      return plan("topic",m[1]);
    if (previous && (m=q.match(/^(?:now|next|how about|what about|and)[, ]+(.+)$/i)) && !/^(?:tell|show|what|who|why|how|please|can|could|give)\b/i.test(m[1]))
      return plan(previous.kind,m[1]);
    if (enabled && (m=q.match(/^(?:tell me (?:more )?about|who (?:is|was|are)|what (?:is|was|are)|explain|describe) (.+)$/i)))
      return plan("topic",m[1]);
    return null;
  }

  function sentences(text) {
    // Keep decimal points and initials together. Drop the truncated tail of a search result.
    const lines = (text || "").replace(/\s*\[[0-9, ]+\]/g,"").replace(/\s+/g," ").trim()
      .replace(/\b(Mr|Mrs|Ms|Dr|St|Jr|Sr|Prof|[A-Z])\.\s/g,"$1· ")
      .replace(/([.!?])\s+(?=[A-Z0-9"“])/g,"$1\n").split("\n");
    return lines.map(s=>s.replace(/· /g,". ").trim()).filter(s=>s.length>=15 && !/(?:\.\.\.|…)$/.test(s));
  }
  function cues(subject,lead,other,kind) {
    const picks=[];
    const add=(label,topic,type="topic",aliases=[])=>{
      if (picks.length<2 && plan(type,topic) && !picks.some(x=>x.label===label)) picks.push({label,topic,kind:type,aliases});
    };
    const words=(subject+" "+lead).toLowerCase();
    if (/\beconom(y|ic)\b/.test(words)) {
      const place=subject.replace(/^(?:the )?economy of | economy$/gi,"");
      add("Property",place+" property market","news",["real estate","property market"]);
      add("AI firms",place+" artificial intelligence companies","news",["AI","technology","AI companies"]);
    } else if (/\bsuperhero|comic book/.test(words)) {
      add("Films",subject+" in film","topic",["movies","the movies","film"]);
      add("Villains","List of "+subject+" enemies","topic",["enemies"]);
    } else if (kind === "images") {
      add("Background",subject,"topic",["more information"]);
      add("In the news",subject,"news",["news"]);
    } else {
      if (/\bfilm\b/.test(words)) add("Cast",subject+" cast");
      if (/\bcity\b|\bcountry\b|\bcapital\b/.test(words)) add("History","History of "+subject);
      for (const page of other) {
        if (page.title.length<=38 && page.title!==subject && !/^list of /i.test(page.title))
          add(page.title,page.title);
      }
      add("Images",subject,"images",["pictures"]);
      add("In the news",subject,"news",["news"]);
    }
    return picks;
  }
  function build(request,data) {
    const pages = data.pages || [], news = data.news || [];
    const main = pages[0], kind=request.kind, current=kind==="news", pictures=kind==="images";
    const subject = current ? request.topic : main?.title || request.topic;
    const images = pages.filter(x=>Number.isInteger(x.slot));
    let lines = sentences(main?.extract);
    // Lead with the requested name when an alias resolves to a different article.
    const pos = lines.findIndex(s=>s.toLowerCase().includes(request.topic.toLowerCase()));
    if (pos>0 && pos<4 && !current) lines.unshift(...lines.splice(pos,1));
    const cards=[];
    const pageCard = (body,i) => ({
      label:current?"Background":i===0?"Overview":/\b(18|19|20)\d{2}\b/.test(body)?"Timeline":"Detail "+i,
      body, source:"Wikipedia", url:main.url, slot:main.slot
    });
    if (pictures) {
      for (const page of images) cards.push({label:page===main?"Top match":"Related image",body:page.title,
        caption:page.description,source:"Wikipedia",url:page.url,slot:page.slot});
      if (!cards.length) throw Error("No image previews found. Try a more specific name.");
    } else {
      if (current) {
        if (!news.length) cards.push({label:"No recent reports",body:"I couldn’t verify a current update for "+subject+".",source:""});
        for (const n of news.slice(0,3)) {
          const date=new Date(n.date+"T00:00:00Z").toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
          cards.push({label:date,body:n.title,source:n.source,url:n.url,
            say:"On "+date+", "+n.source+" reported, “"+n.title+".”"});
        }
      }
      if (main) {
        if (!lines.length && main.description) lines=[main.title+" — "+main.description+"."];
        const details=lines.splice(0,current?3:6).map(pageCard);
        if (current && details.length) details[0].say="For background, Wikipedia notes, "+details[0].body;
        cards.push(...details);
      }
      if (!cards.length) throw Error("No matching article found. Try a more specific topic.");
    }
    const choices = cues(subject,main?.extract || "",pages.slice(1),kind);
    return finish({kind,subject,images,cards,choices,rest:main ? lines.map(pageCard):[],request:data.request});
  }
  // Use only figures actually present on the active card. Dates in background
  // material must never look like fresh observations from a news feed.
  function figure(text) {
    const metric = text.match(/(?:[$£€¥₹]\s*)?\b\d+(?:,\d{3})*(?:\.\d+)?(?:%|\s+(?:percent|trillion|billion|million)\b)/i);
    const year = text.match(/\b(?:1[789]|20)\d{2}\b/);
    return (metric || year || [""])[0];
  }
  function finish(b) {
    b.closing = b.choices.length===2 ? "Shall I go further into "+b.choices[0].label+" or "+b.choices[1].label+"?" : "";
    if (b.kind==="images") {
      b.cards.forEach((c,i)=>c.say=i ? "" : "Here’s what I found for "+b.subject+".");
      b.closing="";
    }
    const links = new Map();
    for (const c of b.cards) {
      if (c.url) links.set(c.url,{title:c.source==="Wikipedia" ? c.source+" · "+(b.kind==="images"?c.body:b.subject) : c.source+" · "+c.label,url:c.url});
    }
    b.sources=Array.from(links.values());
    b.text = b.cards.map(c=>b.kind==="images"?c.body:[c.label,c.body,c.source].filter(Boolean).join(" · ")).join("\n\n");
    return b;
  }
  function more(prev) {
    return finish({...prev, cards:prev.rest.slice(0,5),rest:prev.rest.slice(5)});
  }
  return {interpret,build,more,sentences,figure};
})();
if (typeof module !== "undefined") module.exports = Brief;
