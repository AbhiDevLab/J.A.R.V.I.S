// User actions and navigation. A failed or delayed request is never replayed.
"use strict";
const oval = byId("Oval");
const siriWave = byId("SiriWave");
const chatbox = byId("chatbox");
const conversationBox = byId("ConversationChatbox");
const historyList = byId("conversation-history");

async function bounded(promise, ms = 15000) {
  let handle;
  try {
    return await Promise.race([promise, new Promise((_, reject) => {
      handle = setTimeout(() => reject(new Error("No response")), ms);
    })]);
  } finally {
    clearTimeout(handle);
  }
}

// Decorative listening feedback. No additional microphone capture is needed.
for (let i = 0; i < 51; i++) {
  const bar = document.createElement("i");
  bar.style.height = (12 + 83 * Math.sin(i * Math.PI / 50) ** 2 * (0.65 + 0.35 * Math.cos(i * 0.64))) + "%";
  bar.style.animationDelay = (-i * 0.09) + "s";
  byId("siri-container").append(bar);
}
function showHome() {
  if (!briefing.open) oval.prepend(byId("JarvisHood"));
  siriWave.hidden = true;
  response.hidden = true;
  oval.hidden = false;
  byId("Query").textContent = "JARVIS";
  byId("Query").removeAttribute("title");
}
function showRequest() {
  if (!response.hidden) {
    byId("Query").textContent = "JARVIS";
    byId("Query").removeAttribute("title");
  }
  if (!briefing.open) byId("siri-container").append(byId("JarvisHood"));
  $("#Oval").attr("hidden", true);
  $("#SiriWave").attr("hidden", false);
  response.hidden = true;
  $("#SiriWave .siri-message, #SiriWave #siri-container").show();
}
function openConversationViewer(title) {
  oval.prepend(byId("JarvisHood"));
  oval.hidden = siriWave.hidden = response.hidden = true;
  viewer.hidden = false;
  viewer.classList.add("is-active");
  oval.classList.add("in-conversation");
  viewer.setAttribute("aria-hidden", "false");
  byId("ConversationViewerTitle").textContent = title || "Conversation";
  byId("TextInput").hidden = true;
  byId("ConversationTextInput").hidden = false;
  conversationBox.focus();
}
function closeConversationViewer() {
  viewer.classList.remove("is-active");
  viewer.setAttribute("aria-hidden", "true");
  viewer.hidden = true;
  oval.classList.remove("in-conversation");
  oval.hidden = false;
  oval.removeAttribute("hidden");
  siriWave.hidden = true;
  byId("ConversationTextInput").hidden = true;
  byId("TextInput").hidden = false;
  chatbox.focus();
}
window.openConversationViewer = openConversationViewer;
window.closeConversationViewer = closeConversationViewer;

function back() {
  const choices = document.querySelector(".chat-choices");
  if (choices && !briefing.open) {
    choices.remove();
    bounded(eel.cancelChatChoices()()).catch(() => notice("Couldn't dismiss the conversation list."));
  }
  if (briefing.open) briefing.close();
  else if (!viewer.hidden) closeConversationViewer();
  else if (!response.hidden) {
    showHome();
    chatbox.focus();
  }
}
byId("CloseResponse").onclick = byId("ConversationViewerClose").onclick = back;
byId("HoodResponseCopy").onclick = event => copyText(responseText, event.currentTarget);
byId("Notice").querySelector("button").onclick = () => notice("");
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.querySelector("[data-close]").onclick = () => dialog.close();
  dialog.addEventListener("click", event => {
    if (event.target === dialog && event.clientX < dialog.getBoundingClientRect().left) dialog.close();
  });
}
document.querySelectorAll("[data-draft]").forEach(button => {
  button.onclick = () => {
    chatbox.value = button.dataset.draft;
    syncControls();
    chatbox.focus();
  };
});

let historyRevision = 0;
let selectedId = null;
let peekTimer;
function filterHistory() {
  const filter = byId("SearchHistory").value.toLocaleLowerCase().trim();
  let count = 0;
  for (const row of historyList.children) {
    row.hidden = !row.textContent.toLocaleLowerCase().includes(filter);
    if (!row.hidden) count++;
  }
  if (historyList.children.length && !state.switching) {
    byId("HistoryStatus").textContent = count ? "Recent conversations" : "No matching chats";
  }
}
function renderHistory(items) {
  const fragment = document.createDocumentFragment();
  for (const item of items) {
    const row = document.createElement("button");
    const title = document.createElement("strong");
    title.textContent = item.title || "Untitled conversation";
    const meta = document.createElement("small");
    const count = Number(item.message_count || 0);
    meta.append(count + (count === 1 ? " message " : " messages "),
      messageTimestampMarkup(item.updated_at || item.created_at));
    if (item.conversation_id === selectedId) row.setAttribute("aria-current", "true");
    row.append(title, meta);
    row.onclick = () => switchConversation(item);
    fragment.append(row);
  }
  historyList.replaceChildren(fragment);
  byId("HistoryStatus").textContent = items.length ? "Recent conversations" : "No saved conversations yet.";
  filterHistory();
  syncControls();
}
async function refreshConversationHistory() {
  const revision = ++historyRevision;
  byId("RetryHistory").hidden = true;
  historyList.replaceChildren();
  byId("HistoryStatus").textContent = "Loading conversations…";
  historyList.setAttribute("aria-busy", "true");
  try {
    const items = await bounded(eel.getConversationHistory(20)());
    if (revision !== historyRevision) return;
    if (!Array.isArray(items)) throw new Error();
    renderHistory(items);
  } catch {
    if (revision !== historyRevision) return;
    byId("HistoryStatus").textContent = "Couldn’t load history. Check MongoDB and the desktop connection.";
    byId("RetryHistory").hidden = false;
  } finally {
    if (revision === historyRevision) historyList.setAttribute("aria-busy", "false");
  }
}
function openHistorySidebar() {
  hidePeek();
  historyDialog.showModal();
  byId("SearchHistory").value = "";
  byId("SearchHistory").focus();
  if (!state.switching) refreshConversationHistory();
}
function showChatChoices(prompt, items) {
  if (desktop.hidden) return;
  assistantResponse(prompt);
  const list = document.createElement("div");
  list.className = "chat-choices";
  list.setAttribute("role", "group");
  list.setAttribute("aria-label", "Recent saved conversations");
  items.forEach((item, index) => {
    const row = document.createElement("button");
    row.type = "button";
    const number = document.createElement("span");
    number.textContent = index + 1;
    const title = document.createElement("strong");
    title.textContent = title.title = item.title;
    row.append(number, title, messageTimestampMarkup(item.updated_at));
    row.onclick = () => switchConversation(item);
    list.append(row);
  });
  const body = byId(viewer.hidden ? "HoodResponseBody" : "ConversationViewerBody");
  body.lastElementChild.append(list);
  syncControls();
}
function resumeSavedChat(title, result) {
  if (desktop.hidden || !result?.success) return;
  historyRevision++;
  hidePeek();
  hideBriefing();
  selectedId = result.conversation_id;
  historyDialog.close();
  conversationBox.value = "";
  openConversationViewer(title);
  const transcript = byId("ConversationViewerBody");
  transcript.replaceChildren(...result.messages.map(messageNode));
  transcript.scrollTop = transcript.scrollHeight;
  progress("");
  announce("Saved conversation opened");
}
if (window.eel) {
  eel.expose(showChatChoices);
  eel.expose(resumeSavedChat);
}
async function switchConversation(item) {
  if (state.switching || state.sending || state.toggling) return;
  state.switching = true;
  historyRevision++;
  syncControls();
  const label = item ? "Opening conversation…" : "Starting conversation…";
  statusText(label, true);
  byId("HistoryStatus").textContent = label;
  historyList.setAttribute("aria-busy", "true");
  try {
    const result = await bounded(item ? eel.loadConversation(item.conversation_id)() : eel.startNewConversation()());
    if (!result?.success) throw new Error();
    document.querySelector(".chat-choices")?.remove();
    if (item) {
      resumeSavedChat(item.title, result);
    } else {
      hideBriefing();
      selectedId = result.conversation_id;
      historyDialog.close();
      conversationBox.value = "";
      byId("ConversationViewerBody").replaceChildren();
      chatbox.value = "";
      closeConversationViewer();
      showHome();
      announce("New conversation started");
    }
  } catch {
    const problem = "Couldn’t confirm the active conversation. Reopen it from History before continuing.";
    if (historyDialog.open) {
      byId("HistoryStatus").textContent = problem;
      byId("RetryHistory").hidden = false;
    } else notice(problem);
  } finally {
    state.switching = false;
    historyList.setAttribute("aria-busy", "false");
    syncControls();
    statusText(state.continuous ? "Listening" : "Ready", state.continuous);
  }
}
function hidePeek() {
  clearTimeout(peekTimer);
  byId("HistoryPeek").hidden = true;
}
byId("ChatBtn").onmouseenter = () => {
  if (!matchMedia("(hover: hover)").matches) return;
  peekTimer = setTimeout(async () => {
    const revision = historyRevision;
    try {
      const recent = await bounded(eel.getConversationHistory(3)());
      if (revision !== historyRevision || !byId("ChatBtn").matches(":hover") || historyDialog.open) return;
      byId("HistoryPeekList").replaceChildren(...recent.slice(0, 3).map(item => {
        const title = document.createElement("div");
        title.textContent = item.title || "Untitled conversation";
        return title;
      }));
      byId("HistoryPeek").hidden = !recent.length;
    } catch {
      hidePeek();
    }
  }, 450);
};
byId("ChatBtn").onmouseleave = hidePeek;
byId("ChatBtn").onclick = openHistorySidebar;
$("#ConversationViewerHistory").on("click", () => {
  openHistorySidebar();
});
byId("RetryHistory").onclick = refreshConversationHistory;
byId("SearchHistory").oninput = filterHistory;
document.querySelectorAll(".new-chat").forEach(button => {
  button.onclick = () => switchConversation(null);
});

const preferences = byId("Preferences");
const settingsStatus = byId("SettingsSaveStatus");
let settingsRevision = 0;
let saving = false;
let confirmed = {};
function populate(settings) {
  confirmed = settings;
  for (const control of preferences.querySelectorAll("[data-key]")) {
    const value = settings[control.dataset.key];
    if (control.type === "checkbox") control.checked = value === true;
    else {
      const text = String(value ?? "");
      if (control.id === "SettingsVoiceSpeed" && text && !Array.from(control.options).some(o => o.value === text)) {
        control.add(new Option(text + "×", text));
      }
      control.value = text;
    }
  }
}
async function loadSettings() {
  if (saving) return;
  const revision = ++settingsRevision;
  preferences.disabled = true;
  byId("RetrySettings").hidden = true;
  settingsStatus.textContent = "Loading preferences…";
  try {
    const data = await bounded(eel.getSettings()());
    if (revision !== settingsRevision) return;
    if (typeof data?.voice_enabled !== "boolean") throw new Error();
    populate(data);
    preferences.disabled = false;
    settingsStatus.textContent = "Changes save automatically";
  } catch {
    if (revision !== settingsRevision) return;
    settingsStatus.textContent = "Couldn’t read preferences. Check the settings file and reconnect to JARVIS.";
    byId("RetrySettings").hidden = false;
  }
}
byId("SettingsBtn").onclick = () => {
  settingsDialog.showModal();
  loadSettings();
};
byId("RetrySettings").onclick = loadSettings;
preferences.onchange = async event => {
  const field = event.target;
  const value = field.type === "checkbox" ? field.checked : field.value;
  saving = true;
  preferences.disabled = true;
  settingsStatus.textContent = "Saving…";
  try {
    const result = await bounded(eel.saveSettings({ [field.dataset.key]: value })());
    if (!result?.success || !result.settings) throw new Error();
    populate(result.settings);
    settingsStatus.textContent = "Saved";
  } catch {
    populate(confirmed);
    const problem = "Save unconfirmed. Reload settings to check your preferences.";
    settingsStatus.textContent = problem;
    byId("RetrySettings").hidden = false;
    if (!settingsDialog.open) notice(problem);
  } finally {
    saving = false;
    preferences.disabled = !byId("RetrySettings").hidden;
    if (settingsDialog.open && !preferences.disabled && document.activeElement === document.body) field.focus();
  }
};

async function toggleContinuousListening() {
    const enable = !state.continuous;
    if (state.toggling || (enable && (state.sending || state.switching))) return;
    state.toggling = true;
    notice("");
    syncControls();
    statusText(enable ? "Starting microphone" : "Pausing", true);
    try {
        const runtimeResult = await bounded(eel.setContinuousListening(enable)());
        if (!runtimeResult || !runtimeResult.success) {
            notice(runtimeResult?.message || "Voice mode is unavailable. Check your microphone.");
            return;
        }
        setContinuousListeningStatus(runtimeResult.enabled);
        try {
            const saved = await bounded(eel.saveSettings({
                continuous_listening: enable
            })());
            if (!saved?.success) throw new Error();
            if (saved.continuous_listening_state?.success === false) {
                setContinuousListeningStatus(false);
                notice(saved.continuous_listening_state.message || "Couldn’t start the microphone.");
            }
        } catch {
            // A failed pause must never start recording again.
            if (enable) {
                const stopped = await bounded(eel.setContinuousListening(false)());
                if (!stopped?.success) throw new Error();
                setContinuousListeningStatus(false);
            }
            notice("Listening paused. Couldn’t save the preference. Check voice mode after restarting.");
        }
    } catch {
        notice("Microphone state unconfirmed. Check JARVIS before continuing.");
    } finally {
        state.toggling = false;
        syncControls();
        statusText(state.continuous ? "Listening" : "Ready", state.continuous);
    }
}
document.querySelectorAll(".voice-mode-btn, #ContinuousListeningPauseBtn").forEach(button => {
  button.onclick = toggleContinuousListening;
});

async function submitRequest(input, voice) {
  if (state.sending || state.switching || state.toggling || desktop.hidden || (voice && state.continuous)) return;
  const message = input.value.trim();
  if (!voice && !message) return;
  state.sending = true;
  notice("");
  if (!voice) input.value = "";
  syncControls();
  statusText(voice ? "Listening" : "Sending", true);
  if (!state.continuous && viewer.hidden && !(voice && document.querySelector(".chat-choices"))) showRequest();
  progress(voice ? "Listening…" : "Sending…");
  input.focus();
  let problem;
  try {
    if (voice) eel.playAssistantSound();
    const result = await bounded(voice ? eel.allCommands()() : eel.allCommands(message)(), 180000);
    if (result?.success === false) problem = result.message || "JARVIS couldn’t accept the request.";
    else if (result?.queued) announce("Request queued");
  } catch {
    problem = "No confirmation from JARVIS. Check the result before sending again.";
  } finally {
    state.sending = false;
    if (problem) {
      if (!voice && !input.value) input.value = message;
      notice(problem);
    }
    if (!state.continuous) ShowHood();
    syncControls();
  }
}
for (const form of document.querySelectorAll(".composer")) {
  const input = form.querySelector("input");
  input.oninput = syncControls;
  form.onsubmit = event => {
    event.preventDefault();
    submitRequest(input, false);
  };
  form.querySelector(".microphone").onclick = () => submitRequest(input, true);
}
document.addEventListener("keydown", event => {
  if (event.repeat || event.isComposing || desktop.hidden || document.querySelector("dialog[open]")) return;
  if (event.key === "Escape") {
    if (!byId("Notice").hidden) notice("");
    else if (!byId("HistoryPeek").hidden) hidePeek();
    else back();
  } else if ((event.altKey || event.metaKey) && event.key.toLowerCase() === "j") {
    event.preventDefault();
    submitRequest(viewer.hidden ? chatbox : conversationBox, true);
  }
});

function disconnected() {
  hideBriefing();
  byId("BriefGuide").close();
  settingsDialog.close();
  historyDialog.close();
  hideFaceAuth();
  desktop.hidden = true;
  byId("Start").hidden = false;
  byId("TryAgain").hidden = true;
  byId("Reconnect").hidden = false;
  byId("WishMessage").textContent = "Connection lost. Check that the desktop app is running, then reconnect.";
}
byId("Reconnect").onclick = () => location.reload();
byId("TryAgain").onclick = async () => {
  hideTryAgain();
  try {
    await bounded(eel.retryVoiceAuth()(), 90000);
  } catch {
    disconnected();
  }
};
document.addEventListener("DOMContentLoaded", async () => {
  try {
    // Eel creates the socket in its own DOMContentLoaded listener.
    window.eel?._websocket?.addEventListener("close", disconnected);
    await bounded(eel.init()(), 180000);
    if (desktop.hidden && byId("TryAgain").hidden) {
      hideFaceAuth();
      byId("Reconnect").hidden = false;
    }
  } catch {
    disconnected();
  }
});
