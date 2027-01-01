// Connections save explicitly. Secrets never come back from Python.
(() => {
  const page = byId("ConnectionsPage"), fields = byId("ConnectionFields");
  const role = byId("ConnectionRole"), provider = byId("ProviderChoice");
  const base = byId("ProviderBase"), key = byId("ProviderKey"), model = byId("ProviderModel");
  const fallback = byId("ProviderFallback"), models = byId("ListedModels");
  const result = byId("ConnectionResult"), reset = byId("ResetProvider");
  let endpoints = {}, current, revision = 0;

  function status(message = "", state = "") {
    result.textContent = message;
    result.dataset.state = state;
  }
  function values() {
    return {provider:provider.value, base_url:base.value, key:key.value,
      model:model.value, fallback:fallback.value};
  }
  function clearModels() {
    models.hidden = true;
    models.replaceChildren();
    byId("ProviderIDs").replaceChildren();
  }
  function explainKey() {
    const reuse = provider.value === current?.provider && base.value === current.base_url && current.has_key;
    key.placeholder = reuse ? "Key configured · type to replace" : "Enter key or use this endpoint’s environment key";
    byId("KeyNote").textContent = "New keys are protected by Windows for your account. Changing the endpoint clears this field.";
  }
  function showProfile(data) {
    current = data.profile;
    endpoints = data.endpoints;
    provider.value = current.provider;
    base.value = current.base_url;
    base.readOnly = !["custom","omniroute"].includes(provider.value);
    model.value = current.model;
    fallback.value = current.fallback;
    key.value = "";
    clearModels();
    explainKey();
    fields.disabled = false;
    reset.hidden = !current.saved;
  }
  function renderModels(data) {
    clearModels();
    const names = Object.keys(data.models);
    const vision = role.value === "vision";
    const priority = name => vision ? data.free.includes(name) ? 0 : data.models[name] ? 1 : 2 : 0;
    names.sort((a,b) => priority(a)-priority(b) || a.localeCompare(b));
    models.add(new Option("Choose from " + names.length + " models", ""));
    const options = document.createDocumentFragment();
    for (const name of names) {
      models.add(new Option((data.models[name] ? "Image · " : "") + name, name));
      options.append(new Option("", name));
    }
    byId("ProviderIDs").append(options);
    models.hidden = false;
    const missing = model.value && !names.includes(model.value);
    const note = missing ? "The current ID is missing from this list. " : "";
    status(note + (vision ? "Listed free image models appear first. Test the selected ID before sharing your screen."
      : "Choose the exact ID to test."), missing ? "error" : "");
  }
  async function request(operation) {
    const id = ++revision;
    const input = values();
    if (operation === "read") {
      current = null;
      reset.hidden = true;
      key.value = model.value = fallback.value = base.value = "";
      clearModels();
    }
    role.disabled = fields.disabled = reset.disabled = true;
    status({read:"Loading connection…", list:"Loading model IDs…", test:"Testing the selected model…",
      save:"Saving connection…", reset:"Restoring environment settings…"}[operation]);
    try {
      const response = await bounded(eel.aiConnection(operation, role.value,
        ["read","reset"].includes(operation) ? null : input)(), 75000);
      if (revision !== id) return;
      if (!response?.success) {
        if (operation === "read") reset.hidden = false;
        status(response?.message || "Request failed. Check the provider and try again.", "error");
      } else if (operation === "list") renderModels(response);
      else if (operation === "test") status(response.message + " Test only. Save to apply any changes.", "ok");
      else {
        showProfile(response);
        status(operation === "read" ? (current.saved ? "Using saved connection" : "Using environment settings")
          : "Connection applied to new requests.", "ok");
      }
    } catch {
      if (revision === id) status("Could not verify the result. Reopen AI connections to check.", "error");
    } finally {
      if (revision === id) {
        fields.disabled = !current;
        role.disabled = reset.disabled = false;
      }
    }
  }
  function openRole() {
    const vision = role.value === "vision";
    byId("ConnectionNote").textContent = vision
      ? "Test a generated image of five digits. Your screen and camera stay private during this test. Provider quotas may apply."
      : "Test a short message without sharing any chat history. Provider quotas may apply.";
    byId("FallbackRow").hidden = vision;
    byId("TestProvider").textContent = vision ? "Test vision" : "Test connection";
    request("read");
  }
  function switchPanel(ai) {
    revision++;
    key.value = "";
    page.hidden = !ai;
    byId("PreferencesPage").hidden = ai;
    byId("ConnectionsTab").setAttribute("aria-pressed", String(ai));
    byId("PreferencesTab").setAttribute("aria-pressed", String(!ai));
    settingsDialog.scrollTop = 0;
    if (ai) openRole();
  }
  byId("PreferencesTab").onclick = () => switchPanel(false);
  byId("ConnectionsTab").onclick = () => switchPanel(true);
  settingsDialog.addEventListener("close", () => switchPanel(false));
  role.onchange = openRole;
  provider.onchange = () => {
    const same = provider.value === current.provider;
    base.value = same ? current.base_url : endpoints[provider.value];
    base.readOnly = !["custom","omniroute"].includes(provider.value);
    model.value = same ? current.model : "";
    fallback.value = same ? current.fallback : "";
    key.value = "";
    explainKey();
    clearModels();
    status();
  };
  base.oninput = () => { key.value = ""; clearModels(); explainKey(); };
  fields.oninput = () => status();
  key.oninput = clearModels;
  models.onchange = () => { if (models.value) model.value = models.value; status(); };
  byId("ListProviderModels").onclick = () => request("list");
  byId("TestProvider").onclick = () => request("test");
  byId("SaveProvider").onclick = () => request("save");
  reset.onclick = () => {
    if (window.confirm("Remove the saved " + role.value + " connection and its stored key?")) request("reset");
  };
})();
