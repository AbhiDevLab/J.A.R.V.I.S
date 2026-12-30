"use strict";
const $ = id => document.getElementById(id);
const requests = new Map();
let sequence = 0;
function native(op, args = {}) {
  return new Promise((resolve, reject) => {
    const id = ++sequence;
    requests.set(id, {resolve,reject});
    try {
      const payload = JSON.stringify({id,op,args});
      if (payload.length > 8000000) {
        requests.delete(id);
        reject(Error("Too much data for one request. Try a smaller photo or fewer messages."));
        return;
      }
      window.Phone.send(payload);
    }
    catch (_) { requests.delete(id); reject(Error("Android services unavailable.")); }
  });
}
window.receive = encoded => {
  const msg = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(encoded), c => c.charCodeAt(0))));
  if (msg.type === "answer") {
    const reply = msg.value, handler = requests.get(reply.id);
    if (!handler) return;
    requests.delete(reply.id);
    if (reply.error) handler.reject(Error(reply.error));
    else handler.resolve(reply.value);
  } else if (msg.type === "meter" && busy === "Listening") {
    window.orbLevel = Number(msg.value) || 0;
  } else if (msg.type === "partial" && busy === "Listening" && msg.value) {
    $("feedback").textContent = msg.value;
  } else if (msg.type === "background") {
    hands = false;
    image = "";
    if (busy === "Listening" || busy === "Speaking" || Deck.searching || busy === "Waiting for permission") stop();
    else renderControls();
  }
};
window.goBack = () => {
  if ($("lightbox").open) $("lightbox").close();
  else if ($("sheet").open) $("sheet").close();
  else if (!$("notice").hidden) notice("");
  else if (busy || hands) stop();
  else if (Deck.visible()) { Deck.close(); renderMessages(); }
  else if (tab !== "home") navigate("home");
  else if (state.active) freshChat();
  else return false;
  return true;
};

const id = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), n => n.toString(16).padStart(2,"0")).join("");
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const node = (kind, text, cls) => {
  const el = document.createElement(kind);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const button = (text, callback) => {
  const control = node("button",text);
  control.type = "button";
  control.onclick = () => run(callback);
  return control;
};
let loaded = false, hands = false, busy = "", tab = "home", revision = 0, info = {}, image = "";
let state = {chats:[],memories:[],active:"",lang:"en",read:false,rate:"0.96",cloud:false,system:false};
let toastTimer, modelBusy = false, syncing = false;
const active = () => state.chats.find(c => c.id === state.active);
const time = ms => new Date(ms).toLocaleString(undefined,{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"});

function notice(message, persistent = false) {
  clearTimeout(toastTimer);
  $("notice").hidden = !message;
  $("notice").querySelector("span").textContent = message;
  if (!persistent) toastTimer = setTimeout(() => { $("notice").hidden = true; }, 5500);
}
$("notice").querySelector("button").onclick = () => notice("");
async function run(work) {
  try { await work(); }
  catch (err) {
    if (err.message === "Stopped") return;
    hands = false;
    renderControls();
    if (err.message !== "Cancelled") notice(err.message,true);
  }
}
function save() {
  if (!loaded) return Promise.reject(Error("Storage unavailable. Reopen the app."));
  Brain.bound(state);
  return native("save",{state});
}
function sheet(title, body, actions) {
  const panel = $("sheet");
  panel.querySelector("h2").textContent = title;
  panel.querySelector("p").textContent = body;
  $("options").replaceChildren(...Object.entries(actions).map(([label,act]) =>
    button(label, () => { panel.close(); return act(); })));
  panel.showModal();
  panel.scrollTop = 0;
}
$("cancel").onclick = () => $("sheet").close();

function renderControls() {
  const typing = !!$("prompt").value.trim();
  $("mic").hidden = typing || !!busy || hands;
  $("handsfree").hidden = typing || !!busy || hands;
  $("handsfree").setAttribute("aria-pressed",String(hands));
  $("send").hidden = !typing || !!busy || hands;
  $("stop").hidden = !busy && !hands;
  for (const key of ["mic","send","handsfree","new","attach"]) $(key).disabled = !loaded || !!busy || hands;
  $("preview").hidden = !image;
  if (image) $("preview").querySelector("img").src = "data:image/jpeg;base64," + image;
  else $("preview").querySelector("img").removeAttribute("src");
  $("feedback").classList.toggle("busy",!!busy);
  $("feedback").textContent = !loaded ? "Opening private storage…" : busy
    ? busy + (hands ? " · Hands-free" : "") + "…" : hands ? "Hands-free on" : image ? "Photo requires cloud confirmation" : "";
  $("mode").textContent = state.cloud ? "CLOUD · " + info.provider : info.briefings ? "LOCAL AI · ONLINE BRIEFINGS" : "ON DEVICE";
  $("mode").classList.toggle("online",state.cloud || !!info.briefings);
  $("briefHelp").disabled=!!busy || hands || !loaded;
  $("orb").disabled=!loaded;
  document.body.dataset.activity = busy==="Listening"?"listen":busy==="Speaking"?"speak":busy?"think":"idle";
  if (busy!=="Listening") window.orbLevel=0;
  $("welcomeTitle").textContent=busy==="Listening"?"I’m listening":busy==="Speaking"?"J.A.R.V.I.S":busy?"One moment…":"How can I help?";
  $("orb").setAttribute("aria-label",busy || hands?"Stop":"Start hands-free conversation");
  Deck.controls();
}
function setBusy(label) { busy = label; renderControls(); }
function stop() {
  revision++;
  Deck.interrupt();
  hands = false;
  if (tab==="home") renderMessages();
  setBusy("");
  native("stop").catch(() => {});
}
function navigate(next) {
  if (!loaded) return;
  if (next !== "home" && (hands || busy)) stop();
  if (next!=="home") Deck.close();
  tab = next;
  for (const el of document.querySelectorAll("main > section")) el.hidden = el.id !== tab;
  for (const b of document.querySelectorAll("[data-tab]")) {
    if (b.dataset.tab === tab) b.setAttribute("aria-current","page");
    else b.removeAttribute("aria-current");
  }
  if (tab === "home") renderMessages();
  if (tab === "chats") renderHistory();
  if (tab === "memory") renderFacts();
  if (tab === "settings") renderSettings();
  renderControls();
}
document.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => navigate(b.dataset.tab));
function freshChat() {
  Deck.close();
  state.active = "";
  image = ""; $("prompt").value = "";
  navigate("home");
  run(save);
}
$("new").onclick = freshChat;
function renderMessages() {
  const chat = active(), list = $("transcript");
  const messages = chat ? chat.messages : [];
  $("welcome").hidden = messages.length > 0 || Deck.visible();
  list.hidden = messages.length === 0 || Deck.visible();
  const fragment = document.createDocumentFragment();
  for (const m of messages) {
    const entry = node("article",undefined,m.role);
    const body = node("p",m.text);
    const stamp = node("time",time(m.time));
    if (m.role === "assistant") {
      const meta = node("div","JARVIS","meta");
      meta.append(stamp);
      entry.append(meta,body,button("Copy",async () => {
        await native("copy",{text:m.text});
        notice("Copied");
      }),button("Listen", async () => {
        if (busy || hands) return;
        const rev = ++revision;
        try { await speak(m.text); }
        finally { if (revision === rev) setBusy(""); }
      }));
      for (const {url,title} of m.sources || []) {
        const link=button(title+" ↗",()=>Deck.source(url,title));
        link.className="savedSource";
        entry.append(link);
      }
    } else entry.append(body,stamp);
    fragment.append(entry);
  }
  list.replaceChildren(fragment);
  if (list.lastElementChild) {
    const last = list.lastElementChild;
    list.scrollTop = Math.min(list.scrollHeight - list.clientHeight,
      last.getBoundingClientRect().top - list.getBoundingClientRect().top + list.scrollTop - 10);
  }
}
function renderHistory() {
  const filter = $("search").value.toLowerCase().trim();
  const chats = state.chats.filter(c=>c.messages.some(m=>m.text.toLowerCase().includes(filter)));
  $("history").replaceChildren();
  if (!chats.length) $("history").append(node("p",filter ? "No matching chats." : "Your conversations will appear here."));
  for (const c of chats) {
    const row = node("div",undefined,"row");
    const open = button("",() => {
      state.active = c.id;
      $("prompt").value = ""; image = "";
      navigate("home"); return save();
    });
    open.append(node("strong",c.messages[0].text),node("span",time(c.messages[c.messages.length-1].time),"small"));
    row.append(open,button("Delete",() => sheet("Delete this chat?","This removes the local copy.",{
      "Delete":async () => {
        state.chats = state.chats.filter(x=>x.id !== c.id);
        if (state.active === c.id) state.active = "";
        renderHistory(); await save();
      }})));
    $("history").append(row);
  }
}
$("search").oninput = renderHistory;
function remember(text) {
  const found = state.memories.find(m=>m.text.toLowerCase() === text.toLowerCase());
  if (found) return "That’s already saved.";
  if (state.memories.length >= 100) return "Memory is full. Remove a note to make room.";
  state.memories.unshift({id:id(),text});
  return "I’ll remember that.";
}
function renderFacts() {
  $("facts").replaceChildren();
  for (const fact of state.memories) {
    const row = node("div",undefined,"row");
    row.append(node("p",fact.text),button("Forget", () => sheet("Forget this memory?",fact.text,{
      "Forget": async () => {
        state.memories = state.memories.filter(m=>m.id!==fact.id);
        renderFacts(); await save();
      }})));
    $("facts").append(row);
  }
  if (!state.memories.length) $("facts").append(node("p","No saved notes yet."));
}
$("add").onsubmit = event => {
  event.preventDefault();
  if (!$("note").value.trim()) return;
  run(async () => {
    const response = remember($("note").value.trim());
    $("note").value = ""; renderFacts();
    await save(); notice(response);
  });
};

async function resolveRequest(text, history, photo, route) {
  if (route.op === "answer") return route.text;
  if (route.op === "remember") return remember(route.text);
  if (route.op === "action" || route.op === "battery") return native(route.op,route);
  if (route.op === "pc") {
    if (!info.pc) return "Pair your computer in Settings before requesting desktop actions.";
    const result = await native("desktop",{op:"launch",action:route.action});
    return result.ok ? "Request approved on the PC." : "Desktop request declined.";
  }
  if (state.cloud || photo) {
    if (!info.provider) throw Error("Configure a cloud provider in Settings first.");
    setBusy("Waiting for " + info.provider);
    return native("cloud",{text,history:history.slice(-8),image:photo});
  }
  setBusy("Thinking on device");
  const words = new Set(text.toLocaleLowerCase().split(/\s+/).filter(t=>t.length>2));
  const facts = state.memories.filter(m=>m.text.toLocaleLowerCase().split(/\s+/).some(w=>words.has(w)))
    .slice(0,3).map(m=>m.text).join("\n").slice(0,500);
  return native("local",{text,history:history.slice(-6),facts});
}
function speak(text,preferred) {
  setBusy("Speaking");
  const lang = /[\u0900-\u097f]/.test(text) ? "hi" : preferred || state.lang;
  return native("speak",{text,lang,rate:Number(state.rate)});
}
async function submit(text, rev, intent, voice, route) {
  if (!text || !loaded) return;
  text = text.slice(0,1800);
  const photo = image;
  image = "";
  let chat = active();
  if (!chat) { chat = {id:id(),messages:[]}; state.active = chat.id; }
  state.chats = [chat,...state.chats.filter(c=>c.id!==chat.id)].slice(0,40);
  const history = chat.messages.slice(-8).map(({role,text})=>({role,text}));
  chat.messages.push({id:id(),role:"user",text,time:Date.now()});
  chat.messages = chat.messages.slice(-99);
  // Keep the listening orb on stage until the first visual result is ready.
  if (!intent || history.length) renderMessages();
  setBusy("Working");
  await save();
  if (rev !== revision) return;
  let response, board;
  try {
    if (intent) {
      board = await Deck.lookup(intent,rev);
      response = board.text;
    } else response = await resolveRequest(text,history,photo,route);
  }
  catch (error) {
    if (rev !== revision) return;
    // A declined upload must not become context sent with the next question.
    chat.messages.pop();
    if (!chat.messages.length) state.active = "";
    renderMessages();
    await save();
    if (!$("prompt").value) $("prompt").value = text;
    if (photo) image = photo;
    renderControls();
    throw error;
  }
  if (rev !== revision) return;
  if (board) Deck.show(board);
  else if (Deck.visible()) Deck.close();
  const reply = {id:id(),role:"assistant",text:String(response).slice(0,16000),time:Date.now()};
  if (board) reply.sources=board.sources;
  chat.messages.push(reply);
  renderMessages();
  await save();
  if (rev === revision && (state.read || hands || (voice && board))) {
    if (board) await Deck.narrate(rev);
    else await speak(response);
  }
}
async function begin(voice, continuous, selected) {
  if (!loaded || busy || hands || modelBusy) return;
  const rev = ++revision;
  hands = continuous;
  let silent = 0;
  notice("");
  try {
    do {
      let text;
      if (voice) {
        setBusy("Listening");
        text = (await native("listen",{lang:state.lang,system:state.system})).trim();
        if (rev !== revision) break;
        if (!text) {
          if (hands && ++silent < 2) continue;
          notice("I didn’t catch that. Tap the mic to try again.");
          break;
        }
        if (hands && /^(stop listening|pause listening|सुनना बंद करो)[.!]?$/i.test(text)) break;
      } else if (selected) {
        text=selected.label;
      } else {
        text = $("prompt").value.trim();
        $("prompt").value = "";
        resize();
      }
      silent = 0;
      const route = image ? {op:"model"} : Brain.route(text,state.memories,state.lang);
      const ordinal = Deck.current && /^[12][.!?]?$/.test(text);
      const intent = image ? null : selected || (route.op==="model" || ordinal
        ? Brief.interpret(text,Deck.current,info.briefings) : null);
      if (intent?.kind==="dismiss") {
        hands=false;
        freshChat();
        notice("Standing by.");
        break;
      }
      if (intent?.kind==="greet") {
        const line="For you, sir. Always.";
        if (voice || state.read) await speak(line,"en");
        else notice(line);
      } else {
        await submit(text,rev,intent,voice,route);
      }
      if (hands) await sleep(450);
    } while (hands && rev === revision);
  } finally {
    if (rev === revision) { hands = false; setBusy(""); }
  }
}
function resize() {
  $("prompt").style.height = "auto";
  $("prompt").style.height = Math.min(110,$("prompt").scrollHeight) + "px";
  renderControls();
}
$("composer").onsubmit = e => { e.preventDefault(); run(()=>begin(false,false)); };
$("prompt").oninput = resize;
$("prompt").onkeydown = e => {
  if (e.key === "Enter" && !e.isComposing && !e.shiftKey) {
    e.preventDefault();
    if (!e.repeat) run(()=>begin(false,false));
  }
};
$("mic").onclick = () => run(()=>begin(true,false));
$("handsfree").onclick = () => run(()=>begin(true,true));
$("stop").onclick = stop;
$("orb").onclick = () => busy || hands ? stop() : run(()=>begin(true,true));
Deck.init();
$("clearImage").onclick = () => { image = ""; renderControls(); };
document.querySelectorAll("[data-text]").forEach(b => b.onclick = () => {
  $("prompt").value = b.dataset.text;
  resize(); $("prompt").focus();
});

function renderSettings() {
  $("onlineBrief").checked=!!info.briefings;
  $("engine").textContent = info.large ? "Qwen2.5 · 0.5B" : "SmolLM2 · 135M";
  $("model").hidden = info.large;
  $("removeModel").hidden = !info.large;
  $("providerInfo").textContent = info.provider ? info.provider + " · " + info.model :
    "Local by default. Add a key for online chat or visual questions. Each upload asks for confirmation.";
  $("forgetProvider").hidden = !info.provider;
  if (!info.provider) state.cloud = false;
  $("cloud").disabled = !info.provider;
  $("pcInfo").textContent = info.pc ? "Paired with " + info.pc + ". Sync copies recent chats and notes. Deletions stay local." :
    "Optional. Run the desktop pairing helper and import its private file. No PC is required for local chat.";
  $("forgetPC").hidden = $("sync").hidden = !info.pc;
  for (const k of ["lang","rate"]) $(k).value = state[k];
  for (const k of ["read","system","cloud"]) $(k).checked = !!state[k];
}
for (const k of ["lang","rate","read","system","cloud"]) $(k).onchange = () => {
  state[k] = $(k).type === "checkbox" ? $(k).checked : $(k).value;
  renderControls(); run(save);
};
for (const k of ["pair","forgetPC","model","removeModel","provider","forgetProvider"]) {
  $(k).onclick = () => run(async () => {
    if (modelBusy) return;
    modelBusy = true; $(k).disabled = true;
    try {
      await native(k);
      info = await native("status");
      renderSettings(); renderControls(); await save();
      notice("Settings updated");
    } finally { modelBusy = false; $(k).disabled = false; }
  });
}
$("sync").onclick = () => run(async () => {
  if (syncing) return;
  syncing = true;
  $("erase").disabled = $("forgetPC").disabled = $("sync").disabled = true;
  try {
    const chats = state.chats.slice(0,20).map(c=>({id:c.id,messages:c.messages.slice(-40).map(({id,role,time,text})=>({id,role,time,text}))}));
    const result = await native("desktop",{op:"sync",chats,memories:state.memories.slice(0,50)});
    if (!result.ok) throw Error("Desktop sync was declined.");
    Brain.merge(state,result);
    await save(); navigate(tab);
    notice("Synced with your PC");
  } finally { syncing = false; $("erase").disabled = $("forgetPC").disabled = $("sync").disabled = false; }
});
$("license").onclick = () => run(async () => sheet("Notices",await native("license"),{}));
$("erase").onclick = () => sheet("Clear local history?","Delete all chats and saved memories on this phone?",{
  "Delete all":async () => {
    state.chats = []; state.active = ""; state.memories = []; image = "";
    $("prompt").value = ""; $("search").value = ""; $("note").value = "";
    renderMessages(); renderHistory(); renderFacts(); renderControls();
    await save(); notice("Local chats and memory cleared");
  }});
async function attach(op) {
  image = await native(op);
  renderControls();
}
$("attach").onclick = () => {
  if (!info.provider) {
    sheet("Visual questions","Choose a vision-capable cloud model in Settings. Only the image you select and confirm is sent.",{
      "Settings":()=>navigate("settings")});
    return;
  }
  sheet("Ask about a photo","Choose a photo or screenshot, or take a camera preview. You’ll confirm before sending to " + info.provider + ".",{
    "Choose image":()=>attach("pick"),"Camera":()=>attach("photo")
  });
};
run(async () => {
  info = await native("load");
  Object.assign(state, info.state);
  delete info.state;
  loaded = true;
  renderSettings();
  navigate("home");
  await native("ready");
});
