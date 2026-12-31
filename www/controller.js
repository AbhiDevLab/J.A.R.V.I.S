// Eel notifications and DOM rendering. Only hideStart unlocks the workspace.
"use strict";
const byId = id => document.getElementById(id);
const desktop = byId("Desktop");
const viewer = byId("ConversationViewer");
const response = byId("HoodResponse");
const state = { continuous: false, switching: false, sending: false, toggling: false };
const historyDialog = byId("HistorySidebar");
const settingsDialog = byId("SettingsPanel");
const timeFormat = new Intl.DateTimeFormat(undefined, {
  day: "numeric", month: "short", year: "numeric", hour: "numeric",
  minute: "2-digit", second: "2-digit", timeZoneName: "short"
});

function notice(message) {
  byId("NoticeText").textContent = message;
  byId("Notice").hidden = !message;
}
function announce(message) {
  byId("Announcements").textContent = message;
}
function statusText(message, busy = false) {
  desktop.dataset.voice = /^Listening/i.test(message) ? "listen" :
    /^(Reading|Speaking)/i.test(message) ? "speak" : busy ? "think" : "idle";
  const label = byId("SystemStatus");
  if (label.textContent !== message) label.textContent = message;
  label.classList.toggle("busy", busy);
}
function syncControls() {
  const blocked = state.sending || state.switching;
  briefing.sync();
  for (const form of document.querySelectorAll(".composer")) {
    const typing = Boolean(form.querySelector("input").value.trim());
    const mic = form.querySelector(".microphone");
    const send = form.querySelector(".send");
    mic.disabled = blocked || state.continuous || state.toggling;
    mic.hidden = typing;
    send.hidden = !typing;
    send.disabled = blocked || state.toggling;
    form.setAttribute("aria-busy", String(state.sending));
  }
  document.querySelectorAll(".voice-mode-btn, #ContinuousListeningPauseBtn").forEach(button => {
    button.disabled = state.toggling || (!state.continuous && blocked);
  });
  document.querySelectorAll(".new-chat, #conversation-history button, .chat-choices button").forEach(button => {
    button.disabled = blocked || state.toggling;
  });
}

function messageTimestampMarkup(timestamp) {
  const time = document.createElement("time");
  if (!timestamp) return time;
  const date = new Date(timestamp);
  if (!Number.isNaN(date.valueOf())) {
    time.dateTime = time.title = date.toISOString();
    time.textContent = timeFormat.format(date);
  }
  return time;
}

async function copyText(text, button) {
  try {
    await navigator.clipboard.writeText(text);
    button.classList.add("copied");
    setTimeout(() => button.classList.remove("copied"), 1600);
    announce("Copied to clipboard");
  } catch {
    notice("Clipboard access failed. Select the text and press Ctrl+C.");
  }
}

function renderAnswer(body, text) {
  try {
    // Never inject raw model output or allow images to initiate network requests.
    const clean = DOMPurify.sanitize(marked.parse(text, { breaks: true }), {
      RETURN_DOM_FRAGMENT: true,
      ALLOWED_TAGS: ["p", "br", "strong", "em", "ol", "ul", "li", "pre", "code",
        "h1", "h2", "h3", "h4", "h5", "h6", "a", "blockquote", "del", "hr",
        "table", "thead", "tbody", "th", "td", "tr"],
      ALLOWED_ATTR: ["href", "start"],
      ALLOW_DATA_ATTR: false, ALLOW_ARIA_ATTR: false
    });
    for (const link of clean.querySelectorAll("a")) {
      if (/^https?:\/\//i.test(link.getAttribute("href") || "")) {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      } else link.removeAttribute("href");
    }
    for (const block of clean.querySelectorAll("pre")) {
      const copy = document.createElement("button");
      const code = block.textContent;
      copy.textContent = "Copy code";
      copy.onclick = () => copyText(code, copy);
      block.before(copy);
      block.tabIndex = 0;
    }
    if (clean.textContent.trim()) {
      body.append(clean);
      return;
    }
  } catch {
    // Plain text remains available even if the Markdown renderer didn't load.
  }
  body.classList.add("plain");
  body.textContent = text;
}

function messageNode(message) {
  const assistant = message.role === "assistant";
  const text = String(message.content || "");
  const entry = document.createElement("article");
  entry.className = assistant ? "answer" : "question";
  const label = document.createElement("div");
  label.className = "message-meta";
  label.append(assistant ? "JARVIS" : "You", messageTimestampMarkup(message.timestamp));
  const body = document.createElement("div");
  body.className = "message";
  if (assistant) {
    renderAnswer(body, text);
    if (!viewer.hidden) {
      const copy = document.createElement("button");
      copy.textContent = "Copy";
      copy.onclick = () => copyText(text, copy);
      label.append(copy);
    }
  } else {
    body.textContent = text;
  }
  entry.append(label, body);
  return entry;
}
function appendMessage(role, content, timestamp) {
  const target = byId("ConversationViewerBody");
  const follow = role === "user" || target.scrollHeight - target.scrollTop - target.clientHeight < 60;
  const entry = messageNode({ role, content, timestamp: timestamp || Date.now() });
  target.append(entry);
  if (follow) target.scrollTop += entry.getBoundingClientRect().top - target.getBoundingClientRect().top - 16;
}
function progress(label) {
  byId("ConversationProgress").hidden = !label;
  byId("ConversationProgress").textContent = label;
  document.querySelector(".siri-message").textContent = label;
}
function ShowSiriWave() {
  if (desktop.hidden) return;
  progress("Listening…");
  statusText("Listening", true);
  if (viewer.hidden && !briefing.open && !document.querySelector(".chat-choices")) showRequest();
}
function DisplayMessage(message) {
  const label = String(message || "").trim();
  if (desktop.hidden) {
    byId("WishMessage").textContent = label;
    return;
  }
  if (/failed|unavailable|error/i.test(label)) {
    notice(label);
    return;
  }
  const name = label.match(/^(Listening|Recognizing|Thinking|Processing)\b/i)?.[1];
  if (name) {
    statusText(name, true);
    // The background listener reports every one-second poll. Keep the last
    // answer readable until a real transcript arrives.
    if (state.continuous && /^listening$/i.test(name)) progress("");
    else progress(name + "…");
    if (!state.continuous && viewer.hidden && response.hidden && !briefing.open) showRequest();
  } else {
    announce(label);
    if (response.hidden) progress(label);
  }
}
function animateRecognizedQuery(message) {
  if (desktop.hidden) return;
  statusText("Recognized", true);
  progress(message);
}
function senderText(message, timestamp) {
  if (desktop.hidden) return;
  document.querySelector(".chat-choices")?.remove();
  hideBriefing();
  statusText("Thinking", true);
  if (viewer.hidden) {
    showRequest();
    byId("Query").textContent = message;
    byId("Query").title = message;
  } else appendMessage("user", message, timestamp);
  progress(message);
}

let responseText = "";
function assistantResponse(message, timestamp) {
  if (!message) return;
  if (desktop.hidden) {
    byId("WishMessage").textContent = message;
    return;
  }
  progress("");
  hideBriefing();
  statusText("Response ready");
  if (!viewer.hidden) {
    appendMessage("assistant", message, timestamp);
    return;
  }
  if (byId("SiriWave").hidden) showRequest();
  byId("Oval").prepend(byId("JarvisHood"));
  $("#SiriWave .siri-message").hide();
  $("#SiriWave #siri-container").hide();
  const body = byId("HoodResponseBody");
  const entry = messageNode({ role: "assistant", content: message, timestamp: timestamp || Date.now() });
  if (response.hidden) {
    responseText = String(message);
    body.replaceChildren(entry);
    response.hidden = false;
    body.scrollTop = 0;
  } else {
    responseText += "\n\n" + message;
    body.append(entry);
    body.scrollTop += entry.getBoundingClientRect().top - body.getBoundingClientRect().top - 16;
  }
  announce("Response ready. " + String(message).slice(0, 180));
}
function receiverText(message, timestamp) {
  assistantResponse(message, timestamp);
}
function ShowHood() {
  if (desktop.hidden) return;
  progress("");
  statusText(state.continuous ? "Listening" : "Ready", state.continuous);
  if (viewer.hidden && response.hidden && !briefing.open) showHome();
}
function setContinuousListeningStatus(active, message) {
  const listening = !!active;
  state.continuous = listening;
  byId("ContinuousListeningIndicator").hidden = !listening;
  const label = message || "Listening";
  byId("ContinuousListeningStatusText").textContent = label;
  document.querySelectorAll("#ContinuousListeningBtn, #ConversationContinuousListeningBtn").forEach(button => {
    button.setAttribute("aria-pressed", String(listening));
    button.classList.toggle("is-active", listening);
    button.title = listening ? "Pause continuous listening" : "Start continuous listening";
  });
  if (/unavailable|failed/i.test(label)) notice(label + ". Check the input device or type a request.");
  if (!state.sending) statusText(listening ? label : "Ready", listening);
  if (!listening || label === "Listening") progress("");
  syncControls();
}
window.setContinuousListeningStatus = setContinuousListeningStatus;

function hideLoader() {
  byId("FaceAuth").hidden = false;
  byId("WishMessage").textContent = "Checking your identity…";
}
function updateWebcamFrame(jpgBase64, status, score) {
  if (byId("FaceAuth").hidden) return;
  const image = byId("WebcamImage");
  if (jpgBase64) {
    image.src = "data:image/jpeg;base64," + jpgBase64;
    image.hidden = false;
  }
  byId("WebcamStatus").textContent = (status || "Scanning…") +
    (Number.isFinite(score) ? " · Similarity " + score.toFixed(3) : "");
}
function hideFaceAuth() {
  byId("FaceAuth").hidden = true;
  byId("WebcamImage").hidden = true;
  byId("WebcamImage").removeAttribute("src");
}
function hideFaceAuthSuccess() {
  byId("WishMessage").textContent = "Welcome back";
}
function hideStart() {
  hideFaceAuth();
  byId("Start").hidden = true;
  desktop.hidden = false;
  byId("chatbox").focus();
}
function showTryAgain() {
  hideFaceAuth();
  byId("TryAgain").hidden = false;
  byId("TryAgain").focus();
}
function hideTryAgain() {
  byId("TryAgain").hidden = true;
}

if (window.eel) {
  // Eel also discovers these literal registrations when Python scans www.
  eel.expose(hideLoader);
  eel.expose(updateWebcamFrame);
  eel.expose(hideFaceAuth);
  eel.expose(hideFaceAuthSuccess);
  eel.expose(hideStart);
  eel.expose(showTryAgain);
  eel.expose(hideTryAgain);
  eel.expose(ShowSiriWave);
  eel.expose(DisplayMessage);
  eel.expose(animateRecognizedQuery);
  eel.expose(senderText);
  eel.expose(assistantResponse);
  eel.expose(receiverText);
  eel.expose(ShowHood);
  eel.expose(setContinuousListeningStatus);
}
