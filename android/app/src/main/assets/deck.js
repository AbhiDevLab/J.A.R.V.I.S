"use strict";
// Only the current board holds preview bytes. Chat storage contains text and source links.
const Deck = (() => {
  let board, focus = 0, selected, requestActive = false, reading = false;
  const visible = () => !$("briefPanel").hidden;
  const pad = n=>String(n).padStart(2,"0");
  function close() {
    if (board) native("releaseBriefing",{request:board.request}).catch(()=>{});
    board = selected = null;
    reading = requestActive = false;
    $("lightbox").close();
    $("lightbox").querySelector("img").removeAttribute("src");
    $("focusImage").removeAttribute("src");
    for (const k of ["points","thumbnails","imageLabel","follow"]) $(k).replaceChildren();
    $("briefPanel").hidden = true;
    $("welcome").prepend($("orb"));
    document.body.classList.remove("presenting");
  }
  function source(url,title) {
    if (!url) return;
    if (busy || hands) stop();
    return native("source",{text:url,title});
  }
  function selectImage(pic) {
    selected=pic;
    const image=$("focusImage");
    image.hidden=$("expand").hidden=!pic?.src;
    $("visualNote").hidden=!!pic?.src;
    $("visualNote").textContent=pic && !pic.failed ? "Loading preview…" : "No preview available";
    if (pic?.src) {
      image.alt=pic.title;
      image.src=pic.src;
    } else image.removeAttribute("src");
    const label=$("imageLabel");
    label.replaceChildren();
    if (pic) {
      label.append(node("span",pic.title));
      if (pic.credit) label.append(button("Credit",()=>source(pic.credit,pic.title)));
    }
    for (const b of $("thumbnails").children) b.setAttribute("aria-pressed",String(Number(b.dataset.slot)===pic?.slot));
  }
  function highlight(i,scroll=true) {
    if (!board) return;
    focus = Math.max(0,Math.min(board.cards.length-1,i));
    const items = $("points").children;
    for (let j=0; j<items.length;j++) items[j].classList.toggle("lit",focus===j);
    const target=items[focus], reader=$("reader");
    if (scroll) {
      const delta=target.getBoundingClientRect().top-reader.getBoundingClientRect().top;
      reader.scrollTo({top:reader.scrollTop+delta-3,behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});
    }
    const card=board.cards[focus];
    const pic=board.images.find(x=>x.slot===card.slot);
    if (pic && board.kind==="images") selectImage(pic);
    else if (!selected) selectImage(pic || board.images[0]);
    const figure=$("figure");
    const value=board.kind==="images" ? "" : Brief.figure(card.body);
    figure.hidden=!value;
    figure.textContent=value;
    if (value && !matchMedia("(prefers-reduced-motion: reduce)").matches)
      figure.animate([{opacity:0,transform:"translateY(8px)"},{opacity:1,transform:"none"}],{duration:320});
    $("position").textContent=pad(focus+1)+" / "+pad(board.cards.length);
    $("prev").disabled=focus===0;
    $("next").disabled=focus===board.cards.length-1;
  }
  function jump(i) {
    if (reading) stop();
    highlight(i);
  }
  function controls() {
    if (!visible()) return;
    $("playBrief").disabled=!!busy || hands;
    for (const b of $("follow").children) b.disabled=!!busy || hands || !!image;
  }
  function show(next) {
    board=next;
    selected=null;
    $("briefPanel").hidden=false;
    $("transcript").hidden=$("welcome").hidden=true;
    document.body.classList.add("presenting");
    $("miniOrb").append($("orb"));
    $("subject").textContent=board.subject;
    $("kind").textContent=({news:"CURRENT AFFAIRS",topic:"TOPIC BRIEFING",images:"IMAGE SEARCH"})[board.kind];
    $("points").replaceChildren();
    for (const [i,c] of board.cards.entries()) {
      const row=node("div",undefined,"point");
      const text=button("",()=>jump(i));
      const tag=node("span",pad(i+1)+"   /   "+c.label,"pointLabel");
      const copy=node("span",c.body,"copy");
      const key=board.kind==="images"?"":Brief.figure(c.body);
      if (key) {
        const at=c.body.indexOf(key);
        copy.replaceChildren(c.body.slice(0,at),node("strong",key),c.body.slice(at+key.length));
      }
      text.append(tag,copy);
      if (c.caption) text.append(node("span",c.caption,"small"));
      row.append(text);
      if (c.url) {
        const link=button(c.source+"  ↗",()=>source(c.url,c.body.slice(0,105)));
        link.className="citation";
        row.append(link);
      }
      $("points").append(row);
    }
    $("follow").replaceChildren();
    for (const choice of board.choices) {
      // Never submit a title from the network as a phone command.
      const b=button(choice.label,()=>begin(false,false,choice));
      b.title=choice.topic;
      $("follow").append(b);
    }
    if (board.rest.length && board.kind!=="images") $("follow").append(button("More",()=>begin(false,false,{kind:"continue",label:"More"})));
    $("thumbnails").replaceChildren();
    $("visual").hidden=!board.images.length;
    $("briefBody").classList.toggle("textOnly",!board.images.length);
    for (const pic of board.images) {
      const preview=button("",()=>{
        if (next.kind==="images") jump(next.cards.findIndex(c=>c.slot===pic.slot));
        else selectImage(pic);
      });
      preview.setAttribute("aria-label",pic.title);
      preview.dataset.slot=pic.slot;
      preview.textContent=pad(pic.slot+1);
      $("thumbnails").append(preview);
      const display=()=>{
        if (next!==board) return;
        if (pic.src) {
          const img=node("img");
          img.src=pic.src; img.alt="";
          preview.replaceChildren(img);
        } else {
          preview.disabled=true;
          pic.failed=true;
        }
        if (selected===pic) selectImage(pic);
        if (selected?.failed && pic.src) selectImage(pic);
        if (board.images.every(x=>x.failed)) {
          $("visual").hidden=true;
          $("briefBody").classList.add("textOnly");
          notice("Image previews unavailable. Open a source to view the original.");
        }
      };
      if (pic.src || pic.failed) display();
      else native("thumbnail",{request:next.request,slot:pic.slot}).then(v=>{
        if (/^data:image\/(png|webp|jpeg);base64,/.test(v)) pic.src=v;
      }).catch(()=>{}).then(display);
    }
    $("reader").scrollTop=0;
    $("briefPanel").scrollTop=0;
    highlight(0,false);
    controls();
  }
  async function enable(yes) {
    try { info.briefings=await native("briefings",{enabled:yes}); }
    finally { $("onlineBrief").checked=!!info.briefings; }
    if (!info.briefings) close();
    else if (!busy) notice("Online briefings enabled");
    renderControls();
  }
  async function lookup(req,rev) {
    if (req.kind==="continue") return Brief.more(board);
    if (!info.briefings) {
      setBusy("Waiting for permission");
      await enable(true);
    }
    if (rev!==revision || !info.briefings) throw Error("Cancelled");
    requestActive = true;
    setBusy(req.kind==="images"?"Finding images":req.kind==="news"?"Checking recent reports":"Preparing briefing");
    try {
      const data=await native("lookup",{text:req.topic,kind:req.kind});
      if (rev!==revision) throw Error("Stopped");
      return Brief.build(req,data);
    } finally { if (rev===revision) requestActive=false; }
  }
  async function narrate(rev,from=0) {
    const current=board;
    reading=true;
    try {
      for (let i=from;i<current.cards.length;i++) {
        if (rev!==revision || current!==board) return;
        const c=current.cards[i];
        const line=c.say===undefined?c.body:c.say;
        if (!line) continue;
        highlight(i);
        await speak(line,"en");
      }
      if (current.closing && rev===revision && current===board) await speak(current.closing,"en");
    } finally { if (rev===revision) reading=false; }
  }
  function init() {
    $("briefHelp").onclick=()=>sheet("Visual briefings",
      "Try “What do we know about Bruce Wayne?” or “Show images of Saturn”. Say “Now Jupiter” to switch subjects, or “That’ll be all” to finish. For voice conversation, tap the glowing orb. Online searches use Wikipedia, Wikimedia and Google News.",
      {...(!info.briefings?{"Enable briefings":()=>enable(true)}:{}),
        "Try a topic":()=>{navigate("home");$("prompt").value="What do we know about ";resize();$("prompt").focus();}});
    $("onlineBrief").onchange=()=>run(()=>enable($("onlineBrief").checked));
    $("closeDeck").onclick=()=>{ if (busy || hands) stop(); close(); renderMessages(); };
    $("prev").onclick=()=>jump(focus-1);
    $("next").onclick=()=>jump(focus+1);
    $("playBrief").onclick=()=>run(async()=>{
      if (busy || hands || !board) return;
      const rev=++revision;
      try { await narrate(rev); } finally { if (rev===revision) setBusy(""); }
    });
    $("focusImage").onerror=()=>{
      if (!selected || !selected.src) return;
      selected.failed=true; selected.src="";
      selectImage(selected);
    };
    $("expand").onclick=()=>{
      if (!selected?.src) return;
      const pic=$("lightbox").querySelector("img");
      pic.src=selected.src; pic.alt=selected.title;
      $("lightbox").showModal();
    };
    $("credit").onclick=()=>run(()=>source(selected.credit || selected.url,selected.title));
    $("shrink").onclick=()=>$("lightbox").close();
  }
  return {init,show,visible,lookup,controls,close,narrate,enable,source,
    get current(){return board;},get searching(){return requestActive;},
    interrupt(){reading=requestActive=false;}};
})();
