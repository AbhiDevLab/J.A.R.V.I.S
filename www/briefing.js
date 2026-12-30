"use strict";
// All web-derived content is text, whitelisted source links or decoded local previews.
// Only the user's own text and a closed set of follow-up selectors reach allCommands.
const briefing = (() => {
  const stage = byId("Briefing"), hood = byId("JarvisHood"), zoom = byId("BriefZoom");
  const cards = byId("BriefCards"), choices = byId("BriefChoices"), thumbnails = byId("BriefThumbs");
  const picture = byId("BriefPicture"), expand = byId("BriefExpand"), figure = byId("BriefFigure");
  const pad = n => String(n).padStart(2,"0");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let current = "", board = null, focus = 0, selected, reading = false, timer;
  const make = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text) el.textContent = text;
    return el;
  };
  function source(parent, label, href) {
    if (!/^https:\/\/(?:en\.wikipedia\.org\/wiki\/|news\.google\.com\/(?:rss\/)?articles\/)/.test(href)) return;
    const a = make("a", label + " ↗");
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    parent.append(a);
  }
  function sync() {
    byId("BriefStop").hidden = !reading;
    for (const el of choices.children) el.disabled = reading || state.sending || state.switching || state.toggling;
  }
  function hide() {
    if (!current) return;
    current = "";
    board = selected = null;
    reading = false;
    stage.hidden = true;
    zoom.close();
    picture.removeAttribute("src");
    byId("BriefAura").removeAttribute("src");
    byId("Oval").prepend(hood);
    desktop.classList.remove("presenting");
    for (const el of [cards, thumbnails, choices, byId("BriefCaption"), byId("BriefCredit")]) el.replaceChildren();
    if (viewer.hidden) showHome();
    sync();
  }
  function stop(close = false) {
    if (!current) return;
    const uid = current;
    reading = false;
    sync();
    if (close) {
      hide();
      (viewer.hidden ? chatbox : conversationBox).focus();
    }
    bounded(eel.controlBriefing(uid, close)()).catch(() => notice("Couldn’t confirm Stop. Check your desktop connection."));
  }
  function begin(uid, title) {
    if (desktop.hidden) return;
    hide();
    current = uid;
    desktop.classList.add("presenting");
    byId("BriefOrb").append(hood);
    stage.hidden = false;
    byId("BriefGrid").hidden = true;
    byId("BriefPending").hidden = false;
    byId("BriefKind").textContent = "Public sources";
    byId("BriefSubject").textContent = title;
    statusText("Researching", true);
    progress("");
    sync();
  }
  function selectImage(pic) {
    selected = pic;
    const ok = !!pic?.data;
    expand.hidden = !ok;
    byId("BriefImageState").hidden = ok;
    byId("BriefImageState").textContent = pic?.failed ? "Preview unavailable" : "Loading image…";
    if (ok) {
      picture.alt = pic.title;
      picture.src = pic.data;
      byId("BriefAura").src = pic.data;
      if (!reduced.matches) picture.animate([{opacity:.3, transform:"scale(1.04)"}, {opacity:1, transform:"none"}], 360);
    } else {
      picture.removeAttribute("src");
      byId("BriefAura").removeAttribute("src");
    }
    const related = pic && board.kind==="images" && pic.slot !== board.cards[focus].slot;
    byId("BriefCaption").textContent = (related ? "Related image · " : "") + (pic?.title || "");
    byId("BriefCredit").replaceChildren();
    if (pic) source(byId("BriefCredit"), pic.credit ? "Image credit" : "Source", pic.credit || pic.url);
    for (const el of thumbnails.children) el.setAttribute("aria-pressed",String(Number(el.dataset.slot)===pic?.slot));
  }
  function highlight(index) {
    if (!board || !board.cards.length) return;
    if (index === null) {
      statusText("Speaking", true);
      choices.classList.add("suggesting");
      return;
    }
    focus = Math.max(0, Math.min(index, board.cards.length-1));
    const card = board.cards[focus];
    Array.from(cards.children).forEach((row, i) => row.classList.toggle("lit", i===focus));
    const target = cards.children[focus];
    const top = target.getBoundingClientRect().top - cards.getBoundingClientRect().top;
    cards.scrollTo({top:cards.scrollTop + top - 4, behavior:reduced.matches?"auto":"smooth"});
    byId("BriefPosition").textContent = pad(focus+1) + " / " + pad(board.cards.length);
    byId("BriefPrev").disabled = !focus;
    byId("BriefNext").disabled = focus === board.cards.length-1;
    stage.querySelector(".briefTrack i").style.width = (100*(focus+1)/board.cards.length) + "%";
    figure.hidden = !card.figure;
    figure.textContent = card.figure;
    if (card.figure && !reduced.matches)
      figure.animate([{opacity:0, transform:"translateY(18px)"}, {opacity:1, transform:"none"}], 380);
    const pic = board.images.find(p=>p.slot===card.slot);
    if (!selected || (pic && board.kind === "images")) {
      selectImage(pic?.failed ? board.images.find(p=>p.data) || pic : pic || board.images[0]);
    }
    if (reading) statusText("Reading " + (focus+1) + " of " + board.cards.length, true);
  }
  function jump(index) {
    if (reading) stop();
    highlight(index);
  }
  async function loadImage(uid, pic, btn) {
    try {
      const data = await bounded(eel.briefingImage(uid, pic.slot)(), 22000);
      if (uid !== current) return;
      if (typeof data !== "string" || !data.startsWith("data:image/jpeg;base64,")) throw Error();
      const img = make("img");
      img.alt = "";
      img.src = data;
      await img.decode();
      if (uid !== current) return;
      pic.data = data;
      btn.replaceChildren(img);
      if (selected === pic || selected?.failed) selectImage(pic);
    } catch {
      if (uid !== current) return;
      pic.failed = true;
      btn.disabled = true;
      btn.textContent = "—";
      if (selected === pic) selectImage(board.images.find(p=>p.data) || pic);
      if (board.images.every(p=>p.failed)) {
        byId("BriefGrid").classList.add("textOnly");
        notice("Image previews are unavailable. You can still open the source links.");
      }
    }
  }
  function follow(label, prompt) {
    const btn = make("button",label);
    btn.onclick = () => {
      const input = viewer.hidden ? chatbox : conversationBox;
      if (input.value.trim()) return notice("Send or clear your draft before selecting a follow-up.");
      input.value = prompt;
      submitRequest(input,false);
    };
    choices.append(btn);
  }
  function show(uid, data, speak) {
    if (!uid || uid !== current || desktop.hidden) return;
    board = data;
    reading = speak;
    byId("BriefPending").hidden = true;
    byId("BriefGrid").hidden = false;
    byId("BriefGrid").classList.toggle("textOnly", !board.images.length);
    byId("BriefKind").textContent = ({topic:"Topic briefing",images:"Image search",news:"Current affairs"})[board.kind];
    byId("BriefSubject").textContent = board.title;
    byId("BriefSubject").title = board.title;
    cards.replaceChildren();
    board.cards.forEach((card,i)=>{
      const row = make("article");
      const select = make("button");
      select.onclick = ()=>jump(i);
      const copy = make("span",card.text,"briefCopy");
      if (card.figure && card.text.includes(card.figure)) {
        const start = card.text.indexOf(card.figure);
        copy.replaceChildren(card.text.slice(0,start), make("strong",card.figure), card.text.slice(start + card.figure.length));
      }
      select.append(make("span",pad(i+1)+"   /   "+card.label,"briefLabel"),copy);
      if (board.kind==="images") {
        const caption = data.images.find(pic=>pic.slot===card.slot)?.description;
        if (caption) select.append(make("span",caption,"briefSummary"));
      }
      row.append(select);
      if (card.url) source(row,card.source,card.url);
      cards.append(row);
    });
    choices.replaceChildren();
    choices.classList.remove("suggesting");
    board.choices.forEach((label,i)=>follow(label, i ? "The second one" : "The first one"));
    if (board.more) follow("More","Tell me more");
    thumbnails.replaceChildren();
    for (const pic of board.images) {
      const btn = make("button",pad(pic.slot+1));
      btn.dataset.slot = pic.slot;
      btn.title = pic.title;
      btn.setAttribute("aria-label",pic.title);
      btn.onclick = ()=>board.kind==="images" ? jump(board.cards.findIndex(c=>c.slot===pic.slot)) : selectImage(pic);
      thumbnails.append(btn);
      loadImage(uid,pic,btn);
    }
    cards.scrollTop = 0;
    stage.scrollTop = 0;
    highlight(0);
    sync();
    announce(board.title + ". " + board.cards[0].text);
  }
  function finish(uid, error) {
    if (!uid || current!==uid) return;
    reading = false;
    sync();
    if (error) {
      hide();
      notice(error);
    }
    statusText(state.continuous ? "Listening" : "Ready",state.continuous);
  }
  function greet(text) {
    if (desktop.hidden) return;
    hide();
    if (!viewer.hidden) closeConversationViewer();
    showHome();
    clearTimeout(timer);
    byId("HomeLine").textContent = text;
    timer = setTimeout(()=>byId("HomeLine").textContent="How can I help?", 3600);
    announce(text);
    statusText("Speaking",true);
  }
  byId("BriefClose").onclick = ()=>stop(true);
  byId("BriefStop").onclick = ()=>stop();
  byId("BriefPrev").onclick = ()=>jump(focus-1);
  byId("BriefNext").onclick = ()=>jump(focus+1);
  byId("BriefWide").onclick = async ()=>{
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { notice("Full screen is unavailable in this window."); }
  };
  expand.onclick = ()=>{
    if (!selected?.data) return;
    const img = zoom.querySelector("img");
    img.src = selected.data;
    img.alt = selected.title;
    byId("ZoomCaption").textContent = selected.title;
    zoom.showModal();
  };
  zoom.onclose = ()=>zoom.querySelector("img").removeAttribute("src");
  const guide = byId("BriefGuide");
  byId("BriefHelp").onclick = ()=>guide.showModal();
  byId("OpenBriefSettings").onclick = ()=>{
    guide.close();
    byId("SettingsBtn").click();
    byId("SettingsBriefings").scrollIntoView({block:"center"});
  };
  for (const btn of byId("BriefExamples").children) btn.onclick = ()=>{
    guide.close();
    const input = viewer.hidden ? chatbox : conversationBox;
    input.value = btn.textContent;
    input.focus();
    syncControls();
  };
  return {begin, show, hide, finish, greet, sync, close:()=>stop(true), get open(){return !!current;},
    focus:(uid,index)=>{ if (uid===current && reading) highlight(index); }};
})();

function beginBriefing(uid, title) { briefing.begin(uid, title); }
function showBriefing(uid, payload, read) { briefing.show(uid, payload, read); }
function focusBriefing(uid, index) { briefing.focus(uid, index); }
function finishBriefing(uid, error) { briefing.finish(uid, error); }
function hideBriefing() { briefing.hide(); }
function briefingGreeting(text) { briefing.greet(text); }
if (window.eel) {
  eel.expose(beginBriefing);
  eel.expose(showBriefing);
  eel.expose(focusBriefing);
  eel.expose(finishBriefing);
  eel.expose(hideBriefing);
  eel.expose(briefingGreeting);
}
