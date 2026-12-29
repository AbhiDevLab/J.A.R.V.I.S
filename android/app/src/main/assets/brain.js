// Only direct user input goes through this deterministic router. No eval, shell or model tools.
"use strict";
const Brain = (() => {
  function calculate(expression) {
    const raw = expression.replace(/[×x]/g, "*").replace(/÷/g, "/").replace(/\s/g, "");
    const tokens = raw.match(/\d+(?:\.\d+)?|[()+*/-]/g);
    if (!tokens || tokens.join("") !== raw || tokens.length > 80) return null;
    let pos = 0;
    function atom() {
      if (tokens[pos] === "-") { pos++; return -atom(); }
      if (tokens[pos] === "(") {
        pos++;
        const result = add();
        if (tokens[pos++] !== ")") return NaN;
        return result;
      }
      return Number(tokens[pos++]);
    }
    function product() {
      let value = atom();
      while (["*", "/"].includes(tokens[pos])) value = tokens[pos++] === "*" ? value * atom() : value / atom();
      return value;
    }
    function add() {
      let value = product();
      while (["+", "-"].includes(tokens[pos])) value = tokens[pos++] === "+" ? value + product() : value - product();
      return value;
    }
    const answer = add();
    if (pos !== tokens.length || !Number.isFinite(answer)) return null;
    return String(Number(answer.toPrecision(12)));
  }

  function route(input, memories, lang = "en") {
    const q = input.trim().replace(/^(?:hey\s+)?(?:jarvis|जार्विस)[, ]+/i, "").replace(/[.?!।]+$/, "").trim();
    const local = text => ({ op: "answer", text });
    const action = (kind, text = "") => ({ op: "action", kind, text });
    const hindi = lang === "hi";
    const locale = hindi ? "hi-IN" : "en-IN";
    let m;
    if (/^(hello|hi|hey|नमस्ते|हेलो)( jarvis)?$/i.test(q))
      return local(hindi ? "नमस्ते। मैं आपकी क्या मदद कर सकता हूँ?" : "Hello. What can I help you with?");
    if (/^(what can you do|help|commands)$/i.test(q))
      return local("Ask me a question, or try these commands:\n\n• Remember that I prefer tea\n• What do you remember?\n• Set a timer for 5 minutes\n• Set an alarm for 7:30 am\n• Open Camera\n• Open Wi-Fi settings\n• Navigate to Delhi\n• Calculate (45 + 5) × 2\n\nYour phone asks before opening another app.");
    if (/^(?:what(?:'s| is) (?:the )?(?:current )?time|what time is it|time|कितने बजे हैं|समय बताओ)$/i.test(q))
      return local(new Date().toLocaleTimeString(locale, {hour:"numeric",minute:"2-digit"}));
    if (/^(?:today'?s date|what(?:'s| is) (?:the |today'?s )?date(?: today)?|date|आज की तारीख)$/i.test(q))
      return local(new Date().toLocaleDateString(locale, {weekday:"long",month:"long",day:"numeric",year:"numeric"}));
    if (/^(?:check |show |what is (?:my |the )?)?(?:my |phone )?battery(?: level| status| percentage)?$|^बैटरी बताओ$/i.test(q))
      return {op:"battery"};
    if ((m = q.match(/^(?:remember (?:that )?|make a note (?:that )?|note[: ]+|याद रखो )(.+)$/i))) {
      const fact = m[1].trim();
      if (fact.length > 500) return local("Use a shorter memory of up to 500 characters.");
      return {op:"remember",text:fact};
    }
    if (/^(what do you remember(?: about me)?|show (?:my )?(?:memories|notes)|list (?:my )?(?:memories|notes))$/i.test(q))
      return local(memories.length ? memories.map(m => "• " + m.text).join("\n") : "You haven’t saved any memories yet.");
    if (/^(what(?:'s| is) my name|who am i)$/i.test(q)) {
      const name = memories.find(m => /^my name is /i.test(m.text));
      if (name) return local("Your name is " + name.text.slice(11) + ".");
    }
    if ((m = q.match(/^(?:(?:calculate|what is|what's) )?([0-9.+\-×x*/÷ ()]+)$/i)) && /\d/.test(m[1])) {
      const answer = calculate(m[1]);
      return local(answer === null ? "I couldn’t evaluate that expression." : answer);
    }
    if ((m = q.match(/^(?:set |start )?(?:a )?timer (?:for )?(\d{1,5}) (seconds?|minutes?|hours?)$/i))) {
      const seconds = Number(m[1]) * ({s:1,m:60,h:3600})[m[2].toLowerCase()[0]];
      return seconds > 0 && seconds < 86400 ? action("timer", String(seconds)) : local("Choose a time under 24 hours.");
    }
    if ((m = q.match(/^(?:set )?(?:an? )?alarm (?:for |at )?(\d\d?)(?::(\d\d))?\s*(am|pm)?$/i))) {
      let h = +m[1], min = m[2] || "00";
      if (h > 23 || +min > 59 || (m[3] && (h < 1 || h > 12))) return local("Check the alarm time.");
      if (m[3]) h = h % 12 + (m[3].toLowerCase() === "pm" ? 12 : 0);
      return action("alarm", h + ":" + min);
    }
    if (/^open (?:wi-?fi|wifi settings|wi-fi settings)$/i.test(q)) return action("wifi");
    if (/^(open (?:phone )?settings|सेटिंग खोलो)$/i.test(q)) return action("settings");
    if (/^(open (?:the )?camera|कैमरा खोलो)$/i.test(q)) return action("camera");
    if ((m=q.match(/^(?:dial|call) (\+?[0-9 ()-]{3,24})$/i))) return action("dial",m[1]);
    if ((m=q.match(/^(?:navigate to|directions to|map) (.+)$/i))) return action("map",m[1]);
    if ((m=q.match(/^(?:search (?:the web )?for|google) (.+)$/i))) return action("web",m[1]);
    if ((m=q.match(/^open (notepad|calculator|explorer) on (?:my )?(?:laptop|pc|desktop)$/i)))
      return {op:"pc",action:m[1].toLowerCase()};
    if ((m=q.match(/^(?:open|launch) ([\p{L}\p{N} .&+-]{1,52})$/iu))) return action("app",m[1]);
    return {op:"model"};
  }

  // Merge only bounded text from explicit sync, never credentials, controls or actions.
  function merge(state, data) {
    if (!Array.isArray(data.chats) || !Array.isArray(data.memories)) throw Error("Unexpected sync response.");
    const valid = s => typeof s === "string" && /^[\w-]{1,100}$/.test(s);
    for (const item of data.chats.slice(0,20)) {
      if (!valid(item.id) || !Array.isArray(item.messages)) continue;
      let chat = state.chats.find(c => c.id === item.id);
      if (!chat) {
        chat = {id:item.id,messages:[]};
        state.chats.push(chat);
      }
      const known = new Set(chat.messages.map(m => m.id));
      for (const m of item.messages.slice(-80)) {
        if (!valid(m.id) || known.has(m.id) || typeof m.text !== "string" || !["user","assistant"].includes(m.role)) continue;
        known.add(m.id);
        chat.messages.push({id:m.id,role:m.role,text:m.text.slice(0,4000),time:Number(m.time)>0 && Number(m.time)<1e14 ? Number(m.time) : Date.now()});
      }
      chat.messages.sort((a,b)=>a.time-b.time);
      chat.messages = chat.messages.slice(-100);
    }
    for (const m of data.memories.slice(0,50)) {
      if (valid(m.id) && typeof m.text === "string" && !state.memories.some(k=>k.id===m.id || k.text===m.text))
        state.memories.push({id:m.id,text:m.text.slice(0,500)});
    }
    state.chats = state.chats.filter(c => c.messages.length).slice(0,40);
    state.memories = state.memories.slice(0,100);
  }
  // Keep the encrypted snapshot small enough for a single bridge call on low-memory phones.
  // Retain whole recent messages and always protect the active conversation.
  function bound(state) {
    let remaining = 1500000;
    const ordered = state.chats.slice().sort((a,b) =>
      Number(b.id === state.active) - Number(a.id === state.active));
    for (const chat of ordered) {
      let i = chat.messages.length;
      while (i > 0) {
        const cost = JSON.stringify(chat.messages[i - 1]).length + 1;
        if (remaining < cost) break;
        remaining -= cost;
        i--;
      }
      if (i) chat.messages = chat.messages.slice(i);
    }
    state.chats = state.chats.filter(c=>c.messages.length);
  }
  return {route, calculate, merge, bound};
})();
if (typeof module !== "undefined") module.exports = Brain;
