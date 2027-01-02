"use strict";

// Dashboard module: config-request
async function configurationRequest(domain, action, body) {
  const query = new URLSearchParams();
  if (domain) query.set("domain", domain);
  if (action) query.set("action", action);
  const parameters = query.toString();
  return window.revivalDashboard.request(parameters ? "/api/config?" + parameters : "/api/config", body);
}

// Dashboard module: settings
(() => {
  const section = document.querySelector("#settings");
  const catalogList = document.querySelector("#settings-catalog");
  const catalogMessage = document.querySelector("#settings-catalog-message");
  const selector = document.querySelector("#settings-domain");
  const reload = document.querySelector("#settings-reload");
  const form = document.querySelector("#settings-form");
  const fields = document.querySelector("#settings-fields");
  const runtime = document.querySelector("#settings-runtime");
  const description = document.querySelector("#settings-description");
  const sambaPermissions = document.querySelector("#settings-samba-permissions");
  const message = document.querySelector("#settings-message");
  const exportButton = document.querySelector("#settings-export");
  const importButton = document.querySelector("#settings-import");
  const importFile = document.querySelector("#settings-import-file");
  const actions = Array.from(form.querySelectorAll("[data-settings-action]"));
  const controls = new Map();
  let current = null;
  let busy = false;
  let catalogLoaded = false;
  let loadingCatalog = false;
  let selectedDomain;
  let fanThresholds;

  function node(tag, label) {
    const item = document.createElement(tag);
    if (label !== undefined) item.textContent = label;
    return item;
  }

  function valueOf({field, input, container}) {
    if (fanThresholds && container === fanThresholds && fanThresholds.hidden) return current.values[field.key];
    if (field.options) return field.options[input.selectedIndex];
    if (field.type === "boolean") return input.checked;
    if (field.type === "integer") return input.valueAsNumber;
    return input.value;
  }

  function hasEdits() {
    return current !== null && Array.from(controls.values()).some(control =>
      !Object.is(valueOf(control), current.values[control.field.key]));
  }

  function updateControls() {
    section.setAttribute("aria-busy", String(busy));
    selector.disabled = busy;
    reload.disabled = busy;
    const readOnly = current?.writable === false;
    const blocked = current?.drift || current?.pending;
    fields.disabled = busy || readOnly || blocked;
    if (fanThresholds) {
      fanThresholds.hidden = valueOf(controls.get("profile")) !== "adaptive";
      fanThresholds.disabled = fanThresholds.hidden;
    }
    exportButton.disabled = busy || !current;
    importButton.hidden = Boolean(readOnly);
    importButton.disabled = busy || !current || blocked;
    const edited = hasEdits();
    for (const button of actions) {
      const action = button.dataset.settingsAction;
      button.hidden = !current || readOnly ||
        (Array.isArray(current.actions) && !current.actions.includes(action)) ||
        (action === "rollback" && current.can_rollback !== true);
      button.disabled = busy || blocked || button.hidden ||
        ((action === "save" || action === "validate") && !edited) ||
        (action === "apply" && (edited || !current?.dirty)) ||
        (action === "rollback" && edited);
    }
  }

  function displayValue(field, value) {
    if (field.options) return field.option_labels?.[field.options.indexOf(value)] ?? String(value);
    if (field.type === "boolean") return value ? "Sì" : "No";
    return value === "" ? "Vuoto" : String(value);
  }

  function setValue({field, input}, value) {
    if (field.options) input.selectedIndex = field.options.indexOf(value);
    else if (field.type === "boolean") input.checked = value;
    else input.value = value;
  }

  function addField(field, value, observed, index, container = fields) {
    const wrapper = node("div");
    wrapper.className = "settings-field";
    const input = node(field.options ? "select" : "input");
    input.id = `settings-field-${index}`;
    const label = node("label", field.label);
    label.htmlFor = input.id;
    if (field.options) {
      for (const [optionIndex, optionValue] of field.options.entries()) {
        const option = node("option", displayValue(field, optionValue));
        option.value = String(optionIndex);
        input.append(option);
      }
      input.required = true;
    } else if (field.type === "boolean") {
      input.type = "checkbox";
    } else if (field.type === "integer") {
      input.type = "number";
      input.step = "1";
      input.required = true;
      if (Number.isInteger(field.min)) input.min = String(field.min);
      if (Number.isInteger(field.max)) input.max = String(field.max);
    } else {
      input.type = "text";
      if (Number.isInteger(field.max_length)) input.maxLength = field.max_length;
      if (field.required) input.required = true;
    }
    wrapper.append(label, input);
    if (field.description) {
      const hint = node("small", field.description);
      hint.id = input.id + "-help";
      input.setAttribute("aria-describedby", hint.id);
      wrapper.append(hint);
    }
    if (observed !== undefined && observed !== value) {
      const hint = node("small", `Valore nativo · ${displayValue(field, observed)}`);
      hint.id = input.id + "-observed";
      const previous = input.getAttribute("aria-describedby");
      input.setAttribute("aria-describedby", previous ? `${previous} ${hint.id}` : hint.id);
      wrapper.append(hint);
    }
    container.append(wrapper);
    const control = {field, input, container};
    controls.set(field.key, control);
    setValue(control, value);
  }

  // Group only recognised fields. Each control keeps its schema index and value.
  const sections = new Map([
    ["maintenance", [
      ["Monitoraggio", "smart_minutes raid_monitor_seconds capacity_warn_percent capacity_check_minutes kernel_check_minutes"],
      ["SMART breve", "smart_short_enabled smart_short_weekday smart_short_hour"],
      ["SMART esteso", "smart_long_enabled smart_long_day smart_long_hour"],
      ["Verifica RAID", "raid_check_enabled raid_check_day raid_check_hour"],
      ["Quando rinviare un controllo", "cpu_busy_percent network_busy_mib_s"],
    ]],
    ["storage-protection", [
      ["Protezione termica", "automatic_shutdown critical_temperature"],
      ["Soglie per disco", "drive_1 drive_2 drive_3 drive_4"],
    ]],
    ["rtorrent", [
      ["Limiti di banda", "upload_kib download_kib"],
      ["Porte e connessioni", "listen_port listen_port_end dht_port bind_interface max_connections"],
      ["Trasferimenti e avvio", "download_subdir upload_slots download_slots session_subdir cesa autostart"],
    ]],
    ["amule", [
      ["Servizio e reti", "enabled autostart nickname ed2k kad"],
      ["Porte e connessioni", "tcp_port udp_port bind_interface max_connections max_sources connections_per_five_seconds obfuscation"],
      ["Banda e coda", "download_kib upload_kib queue_size"],
      ["Cartelle e spazio", "incoming_dir temp_dir min_free_mib"],
    ]],
    ["media", [
      ["Server DLNA", "enabled autostart friendly_name interface port profile"],
      ["Raccolta", "library_root directory content_type"],
      ["Indicizzazione", "indexing interval_hours respect_standby"],
    ]],
  ]);

  function showSettings(data, domain) {
    if (data.domain !== domain || !/^[a-f0-9]{64}$/.test(data.revision) ||
        !Array.isArray(data.fields) || !data.values || !data.fields.every(field =>
          Object.hasOwn(data.values, field.key) && ["integer", "boolean", "string"].includes(field.type))) {
      throw new Error("Risposta di configurazione non valida.");
    }
    current = data;
    window.revivalDashboard.setConfigurationTitle(domain, data.title);
    controls.clear();
    fields.replaceChildren();
    fanThresholds = undefined;
    const grouped = new Map();
    for (const [label,keys] of sections.get(domain) ?? []) {
      const group = node("fieldset");
      group.className = "form-grid settings-group";
      group.append(node("legend",label));
      for (const key of keys.split(" ")) grouped.set(key,group);
    }
    data.fields.forEach((field, index) => {
      let container = grouped.get(field.key) ?? fields;
      if (container !== fields && !container.parentNode) fields.append(container);
      if (domain === "thermal" && field.key !== "profile") {
        if (!fanThresholds) {
          fanThresholds = node("fieldset");
          fanThresholds.className = "fan-thresholds form-grid";
          fanThresholds.append(node("legend", "Soglie del profilo adattivo"));
          const hint = node("p", "Low richiede entrambe le temperature entro soglia. Per salire di livello basta che un sensore raggiunga la soglia corrispondente. Imposta valori crescenti per SoC e dischi.");
          hint.className = "field-hint";
          fanThresholds.append(hint);
          fields.append(fanThresholds);
        }
        container = fanThresholds;
      }
      addField(field, data.values[field.key], data.effective?.[field.key], index, container);
    });
    form.hidden = false;
    runtime.classList.toggle("settings-notice", Boolean(data.drift || data.pending));
    const state = data.pending ? "Applicazione interrotta. Verifica lo stato nativo da SSH." : data.drift
      ? "La configurazione nativa diverge. Verifica le modifiche da SSH." : data.dirty
      ? "Impostazioni salvate, applicazione in attesa." : "Impostazioni coerenti con la configurazione nativa.";
    runtime.textContent = `${state} Revisione ${data.revision.slice(0, 12)}.`;
    description.textContent = data.description ?? "";
    sambaPermissions.hidden = domain !== "samba";
    if (domain === "amule" && controls.has("temp_dir") && window.revivalDashboard.hasNativeSession()) {
      const input = controls.get("temp_dir").input;
      const hint = node("small");
      hint.id = input.id + "-mounts";
      hint.hidden = true;
      input.parentElement.append(hint);
      window.revivalDashboard.request("/api/amule?action=summary").then(status => {
        if (current !== data || !hint.isConnected || !status.running) return;
        if (status.payload_mounts === "separate") {
          hint.textContent = "Nel servizio in esecuzione le cartelle sono su mount distinti. Al completamento serve spazio sul volume dati per una seconda copia del file.";
        } else if (status.payload_mounts === "shared") {
          hint.textContent = "Nel servizio in esecuzione le cartelle condividono il mount. Al completamento aMule rinomina il file sul posto.";
        } else {
          return;
        }
        hint.hidden = false;
        input.setAttribute("aria-describedby", [input.getAttribute("aria-describedby"), hint.id].filter(Boolean).join(" "));
      }).catch(() => {});
    }
  }

  function notice(text, warning = false) {
    message.textContent = text;
    message.classList.toggle("settings-notice", warning);
  }

  async function load(domain) {
    if (busy) return;
    if (hasEdits() && !window.confirm("Scartare le modifiche non salvate?")) {
      selector.value = current.domain;
      history.replaceState(null, "", "#settings/" + current.domain);
      window.revivalDashboard.showView();
      return;
    }
    busy = true;
    updateControls();
    notice("Caricamento…");
    try {
      showSettings(await configurationRequest(domain), domain);
      notice("");
    } catch (error) {
      if (current) selector.value = current.domain;
      notice(error.message, true);
    } finally {
      busy = false;
      updateControls();
      if (selectedDomain && selectedDomain !== domain) start();
    }
  }

  const successes = {
    validate: "Valori validi.",
    save: "Modifiche salvate.",
    apply: "Modifiche applicate.",
    rollback: "Revisione precedente ripristinata.",
  };

  async function submit(action) {
    const button = actions.find(candidate => candidate.dataset.settingsAction === action);
    if (!current || !button || button.disabled || busy) return;
    const includesValues = action === "validate" || action === "save";
    if (includesValues && !form.reportValidity()) return;
    if (action === "rollback" && !window.confirm("Ripristinare la revisione precedente?")) return;
    const domain = current.domain;
    const body = {revision: current.revision};
    if (includesValues) {
      body.values = Object.fromEntries(Array.from(controls, ([key, control]) => [key, valueOf(control)]));
    }
    busy = true;
    updateControls();
    notice("Operazione in corso…");
    try {
      const result = await configurationRequest(domain, action, body);
      if (action !== "validate") {
        try {
          showSettings(result.domain ? result : await configurationRequest(domain), domain);
        } catch (_error) {
          current = null;
          form.hidden = true;
          notice(`${successes[action]} Ricarica per leggere la nuova revisione.`, true);
          return;
        }
      }
      notice(successes[action]);
    } catch (error) {
      notice(error.message, true);
    } finally {
      busy = false;
      updateControls();
      if (selectedDomain && selectedDomain !== domain) start();
    }
  }

  function exportSettings() {
    if (!current || exportButton.disabled) return;
    const data = {schema: 1, domain: current.domain, values: current.values};
    const dataUrl = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2), "\n"], {type: "application/json"}));
    const download = node("a");
    download.href = dataUrl;
    download.download = `revival-${current.domain}.json`;
    download.click();
    setTimeout(() => URL.revokeObjectURL(dataUrl), 1000);
  }

  function compatible({field}, value) {
    if (field.options) return field.options.includes(value);
    if (field.type === "integer") {
      return Number.isSafeInteger(value) && (field.min === undefined || value >= field.min) &&
        (field.max === undefined || value <= field.max);
    }
    if (field.type === "boolean") return typeof value === "boolean";
    return typeof value === "string" && (!field.required || value.length > 0) &&
      (field.max_length === undefined || value.length <= field.max_length);
  }

  function importValues(data) {
    if (data?.schema !== 1 || data.domain !== current.domain || !data.values ||
        typeof data.values !== "object" || Array.isArray(data.values)) return null;
    const entries = Array.from(controls.entries());
    const previous = entries.filter(([, {field}]) => !Object.hasOwn(field, "legacy_default"));
    const values = data.values;
    if (Object.keys(values).length === entries.length &&
        entries.every(([key, control]) => Object.hasOwn(values, key) && compatible(control, values[key]))) return values;
    if ((current.domain !== "rtorrent" && current.domain !== "samba") || previous.length === entries.length ||
        Object.keys(values).length !== previous.length ||
        !previous.every(([key, control]) => Object.hasOwn(values, key) && compatible(control, values[key]))) return null;
    return Object.fromEntries(entries.map(([key, {field}]) =>
      [key, Object.hasOwn(values, key) ? values[key] : field.legacy_default]));
  }

  async function importSettings() {
    const file = importFile.files[0];
    importFile.value = "";
    if (!file || !current || importButton.disabled) return;
    if (hasEdits() && !window.confirm("Sostituire le modifiche non salvate con il contenuto del file?")) return;
    busy = true;
    updateControls();
    try {
      if (file.size > 8192) throw new Error("File troppo grande.");
      const values = importValues(JSON.parse(await file.text()));
      if (!values) {
        throw new Error("File incompatibile con le impostazioni di questa sezione.");
      }
      for (const [key, control] of controls) setValue(control, values[key]);
      notice(hasEdits() ? "Impostazioni importate nella bozza. Verifica i valori e salva." : "I valori coincidono con quelli salvati.");
    } catch (error) {
      notice(error instanceof SyntaxError ? "File JSON non valido." : error.message, true);
    } finally {
      busy = false;
      updateControls();
    }
  }

  form.addEventListener("input", updateControls);
  form.addEventListener("submit", event => {
    event.preventDefault();
    submit("save");
  });
  for (const button of actions.filter(button => button.type === "button")) {
    button.addEventListener("click", () => submit(button.dataset.settingsAction));
  }
  selector.addEventListener("change", () => {
    const domain = selector.value;
    load(domain);
    if (busy) {
      history.replaceState(null, "", "#settings/" + domain);
      window.revivalDashboard.showView();
    }
  });
  reload.addEventListener("click", () => catalogLoaded ? load(selector.value) : start());
  exportButton.addEventListener("click", exportSettings);
  importButton.addEventListener("click", () => importFile.click());
  importFile.addEventListener("change", importSettings);

  async function start() {
    if (loadingCatalog) return;
    if (catalogLoaded) {
      if (selectedDomain && selectedDomain !== current?.domain) {
        if (Array.from(selector.options).some(item => item.value === selectedDomain)) {
          selector.value = selectedDomain;
          await load(selectedDomain);
        } else {
          form.hidden = true;
          notice("La sezione richiesta non è disponibile.", true);
        }
      }
      return;
    }
    loadingCatalog = true;
    reload.disabled = true;
    notice("Lettura impostazioni…");
    catalogMessage.hidden = false;
    catalogMessage.textContent = "Lettura delle sezioni disponibili…";
    try {
      const catalog = await configurationRequest();
      if (!Array.isArray(catalog.domains) || !catalog.domains.length || catalog.domains.some(item =>
        !/^[a-z][a-z0-9-]{0,31}$/.test(item?.domain) || typeof item.title !== "string"))
        throw new Error("Impostazioni non disponibili.");
      window.revivalDashboard.setConfigurationCatalog(catalog.domains);
      const ids = new Set(catalog.domains.map(item => item.domain));
      for (const link of document.querySelectorAll("[data-domain]")) {
        link.hidden = !ids.has(link.dataset.domain);
      }
      selector.replaceChildren();
      catalogList.replaceChildren();
      for (const item of catalog.domains) {
        const option = node("option", item.title);
        option.value = item.domain;
        selector.append(option);
        const row = node("li");
        const link = node("a", item.title);
        link.href = "#settings/" + item.domain;
        row.append(link);
        catalogList.append(row);
      }
      catalogLoaded = true;
      catalogMessage.hidden = true;
      notice("");
    } catch (error) {
      catalogMessage.textContent = error.message;
      notice(error.message, true);
    } finally {
      loadingCatalog = false;
      updateControls();
    }
    if (catalogLoaded && selectedDomain) await start();
  }

  document.addEventListener("revival-view", ({detail}) => {
    selectedDomain = detail.view === "settings" && detail.administrator ? detail.domain : undefined;
    if (detail.administrator && ["settings", "configurations"].includes(detail.view)) start();
  });
  document.addEventListener("revival-config-applied", ({detail}) => {
    if (detail.domain === current?.domain && !busy && !hasEdits()) {
      showSettings(detail, detail.domain);
      updateControls();
    }
  });
})();

// Dashboard module: network-address
(() => {
  const section = document.querySelector("#network-management");
  const form = document.querySelector("#network-form");
  const reload = document.querySelector("#network-reload");
  const trialPanel = document.querySelector("#network-trial");
  const deadlineLabel = document.querySelector("#network-deadline");
  const proof = document.querySelector("#network-proof");
  const link = document.querySelector("#network-test-link");
  const incumbent = document.querySelector("#network-incumbent-link");
  const confirm = document.querySelector("#network-confirm");
  const cancel = document.querySelector("#network-cancel");
  const message = document.querySelector("#network-message");
  const runtime = document.querySelector("#network-config-state");
  const fieldset = form.querySelector("fieldset");
  let trial = null;
  let deadline = 0;
  let timer;
  let inFlight = false;
  let loaded = false;

  function proofUrl(candidate, port) {
    if (typeof candidate?.address !== "string" || typeof candidate?.url !== "string") return null;
    if (!/^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$/.test(candidate.address)) return null;
    try {
      const url = new URL(candidate.url);
      if (url.protocol !== "https:" || url.port !== String(port) || url.hostname !== candidate.address ||
          url.pathname !== "/" || url.username || url.password || url.search || url.hash) return null;
      url.hash = "network-view/address";
      return url;
    } catch {
      return null;
    }
  }

  function updateTrial() {
    clearTimeout(timer);
    if (!trial) return;
    const seconds = Math.max(0, Math.ceil((deadline - performance.now()) / 1000));
    deadlineLabel.textContent = seconds
      ? `Ripristino automatico tra ${seconds} s se l'indirizzo resta senza conferma.`
      : "Finestra scaduta. Rileggi lo stato per verificare il ripristino.";
    link.hidden = !trial.url || trial.onCandidate || !seconds;
    confirm.hidden = !trial.onCandidate || !seconds;
    confirm.disabled = inFlight || !seconds;
    cancel.hidden = trial.onCandidate;
    cancel.disabled = inFlight || !seconds;
    incumbent.hidden = !trial.onCandidate || !trial.incumbent || !seconds;
    if (seconds && !document.hidden && !section.closest("[hidden]")) timer = setTimeout(updateTrial, 1000);
  }

  function render(data) {
    if (typeof data?.current !== "object" || !data.current ||
        !Object.hasOwn(data, "trial") || !Object.hasOwn(data, "saved")) {
      throw new Error("Risposta di rete non valida.");
    }
    const {current, saved} = data;
    const modes = {static: "Statico", dhcp: "DHCP", "link-local": "Link-local", unavailable: "Non disponibile"};
    const mode = modes[current.mode] ?? "Non disponibile";
    runtime.replaceChildren(element("p", current.address
      ? `Attivo · ${current.interface} · ${current.address} · ${mode}` : `Indirizzo attivo · ${mode}`));
    if (saved) {
      runtime.append(element("p", `Statico salvato · ${saved.interface} · ${saved.address}/${saved.prefix}`, "field-hint"));
      if (data.restart_required) runtime.append(element("p",
        "L'indirizzo confermato diventa primario al prossimo avvio ordinario.", "field-hint"));
    }
    if (data.dhcp_fallback) runtime.append(element("p",
      "L'indirizzo statico è indisponibile. Revival ha ripreso la configurazione DHCP.", "field-hint"));
    const port = Number.isInteger(data.web_port) && data.web_port >= 1024 && data.web_port <= 65535
      ? data.web_port : 8443;
    trial = data.trial;
    if (trial && typeof trial.native === "boolean" && trial.native !== Boolean(data.native)) {
      runtime.append(element("p", "La prova in corso si gestisce dal listener che l’ha aperta.", "field-hint"));
      trial = null;
    }
    if (trial) {
      if (typeof trial.token !== "string" || !Number.isFinite(trial.seconds_left) ||
          trial.seconds_left < 0) throw new Error("Stato della prova non valido.");
      const url = proofUrl(trial, port);
      const previous = proofUrl({address: current.address, url: `https://${current.address}:${port}/`}, port);
      trial = {...trial, url, onCandidate: url?.origin === location.origin, incumbent: previous};
      if (url) link.href = url.href;
      else link.removeAttribute("href");
      if (previous) incumbent.href = previous.href;
      else incumbent.removeAttribute("href");
      proof.textContent = trial.onCandidate
        ? `Stai usando ${trial.address}. Puoi confermare la nuova configurazione.`
        : url
          ? `Apri il pannello HTTPS su ${trial.address} per confermare. Questa scheda resta disponibile.`
          : "Indirizzo di prova non verificabile. Annulla o attendi il ripristino.";
      deadline = performance.now() + Math.max(0, trial.seconds_left) * 1000;
    } else {
      form.elements.interface.value = saved?.interface ?? current.interface;
      if (!form.elements.interface.value) form.elements.interface.selectedIndex = 0;
      form.elements.address.value = saved?.address ?? "";
      form.elements.prefix.value = saved?.prefix ?? "";
      form.elements.gateway.value = saved?.gateway ?? "";
      form.elements.dns.value = saved?.dns ?? "";
      clearTimeout(timer);
    }
    trialPanel.hidden = !trial;
    form.hidden = Boolean(data.trial) || data.can_trial === false;
    if (!data.trial && data.can_trial === false)
      runtime.append(element("p", "Per la prova IPv4 usa il listener attivo con il certificato del dispositivo e l’indirizzo di ascolto automatico o per interfaccia.", "field-hint"));
    updateTrial();
  }

  async function request(action, body) {
    if (inFlight) return;
    inFlight = true;
    fieldset.disabled = true;
    form.querySelector("[type=submit]").disabled = true;
    reload.disabled = true;
    updateTrial();
    message.textContent = "Operazione in corso…";
    message.classList.remove("settings-notice");
    try {
      const endpoint = "/api/network" + (action ? "?action=" + action : "");
      render(await window.revivalDashboard.request(endpoint, body));
      loaded = true;
      if (action === "confirm") message.textContent = "Configurazione confermata e salvata.";
      else if (action === "cancel") message.textContent = "Prova annullata.";
      else message.textContent = "";
    } catch (error) {
      message.textContent = error.message;
      message.classList.add("settings-notice");
    } finally {
      inFlight = false;
      fieldset.disabled = false;
      form.querySelector("[type=submit]").disabled = false;
      reload.disabled = false;
      updateTrial();
    }
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    const {elements} = form;
    request("trial", {
      interface: elements.interface.value, address: elements.address.value.trim(), prefix: elements.prefix.valueAsNumber,
      gateway: elements.gateway.value.trim(), dns: elements.dns.value.trim(),
    });
  });
  confirm.addEventListener("click", () => {
    if (trial?.onCandidate && deadline > performance.now()) request("confirm", {token: trial.token});
  });
  cancel.addEventListener("click", () => {
    if (trial && !trial.onCandidate && deadline > performance.now()) request("cancel", {token: trial.token});
  });
  reload.addEventListener("click", () => request());
  document.addEventListener("visibilitychange", updateTrial);
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view === "network-view" && detail.page === "address" && detail.administrator) {
      section.hidden = false;
      if (!loaded) request();
    }
    updateTrial();
  });
})();

// Dashboard module: access
(() => {
  const section = document.querySelector("#access");
  const list = document.querySelector("#access-list");
  const reload = document.querySelector("#access-reload");
  const creation = document.querySelector("#access-create");
  const linking = document.querySelector("#access-link");
  const linkForm = document.querySelector("#access-link-form");
  const createForm = document.querySelector("#access-create-form");
  const passwordForm = document.querySelector("#access-password-form");
  const passwordField = document.querySelector("#access-password");
  const message = document.querySelector("#access-message");
  const rename = document.querySelector("#access-rename");
  const renameForm = document.querySelector("#access-rename-form");
  const renameName = renameForm.elements.share_name;
  const renameButton = renameForm.querySelector('button[type="submit"]');
  const renameMessage = document.querySelector("#access-rename-message");
  const setup = element("form", undefined, "detail-section");
  setup.hidden = true;
  const setupSubmit = element("button", "Configura SMB in lettura e scrittura", "button primary");
  setupSubmit.type = "submit";
  setup.append(element("h2", "Primo accesso Samba"),
    element("p", "Prepara Samba per il volume dati. Poi autorizza un utente e avvia il servizio.", "field-hint"), setupSubmit);
  const share = section.querySelector(".identity-share");
  const serviceLink = element("a", "Stato servizi", "button");
  serviceLink.href = "#services";
  share.querySelector(".settings-toolbar").append(serviceLink);
  share.after(setup);
  const permissions = new Map([["read", "Sola lettura"], ["write", "Lettura e scrittura"],
    ["groups", "Solo condivisioni di gruppo"]]);
  let state = null;
  let inFlight = false;
  let needsReload = false;
  let passwordAccount = "";
  let renameConfig = null;
  let renaming = false;

  function closePassword(restoreFocus = false) {
    passwordForm.reset();
    passwordForm.hidden = true;
    if (restoreFocus) {
      const buttons = Array.from(list.querySelectorAll("[data-password-user]"));
      const selected = buttons.find(button => button.dataset.passwordUser === passwordAccount);
      selected?.closest("details").querySelector("summary").focus();
    }
    passwordAccount = "";
  }

  function readPassword(input) {
    const value = input.value;
    if (value.length >= 12 && value.length <= 128 && !/[^ -~]/.test(value)) return value;
    input.setCustomValidity("Usa da 12 a 128 caratteri ASCII stampabili.");
    input.reportValidity();
    return null;
  }

  function button(label, action, name) {
    const control = element("button", label, "button");
    control.type = "button";
    control.setAttribute("aria-label", label + " per " + name);
    control.addEventListener("click", action);
    return control;
  }

  function hasLinuxIdentity(user) {
    return [user.uid, user.gid].every(id => Number.isSafeInteger(id) && id >= 0 && id < 4294967295);
  }

  function showLinuxIdentity(user) {
    const cell = element("td", undefined, "access-linux-identity");
    cell.dataset.label = "Identità Linux";
    if (!hasLinuxIdentity(user)) {
      cell.textContent = "Identità non rilevata";
      return cell;
    }
    cell.append(element("span", `UID ${user.uid} · GID ${user.gid}`));
    if (Array.isArray(user.groups) && user.groups.every(name => typeof name === "string" && name)) {
      cell.append(element("small", user.groups.length ? user.groups.join(", ") : "Nessun gruppo rilevato", "field-hint"));
    }
    return cell;
  }

  function tableUser(user, withIdentity) {
    const row = element("tr");
    row.setAttribute("role", "row");
    const name = element("th", user.name);
    name.scope = "row";
    name.setAttribute("role", "rowheader");
    const policy = element("td");
    policy.dataset.label = "Permesso Samba";
    const select = element("select");
    select.setAttribute("aria-label", `Permesso Samba di ${user.name}`);
    for (const [permission, label] of permissions) {
      if (permission === "groups" && !user.linked) continue;
      const option = element("option", label);
      option.value = permission;
      select.append(option);
    }
    select.value = user.permission;
    if (user.syncing) select.dataset.blocked = "";
    if (user.linked) name.append(element("small", "Utente Linux", "field-hint"));
    const actions = element("td");
    const menu = element("details", undefined, "identity-row-actions");
    const toggle = element("summary", "Gestisci");
    toggle.setAttribute("aria-label", `Gestisci accesso Samba di ${user.name}`);
    const controls = element("div", undefined, "identity-row-buttons");
    const save = button("Salva permesso", () => request("permission",
      {name: user.name, permission: select.value}), user.name);
    save.dataset.permission = user.permission;
    if (user.syncing) save.dataset.blocked = "";
    save.disabled = true;
    select.addEventListener("change", () => {
      save.disabled = inFlight || needsReload || select.value === user.permission;
    });
    const password = button("Cambia password", () => {
      closePassword();
      menu.open = false;
      passwordAccount = user.name;
      document.querySelector("#access-password-heading").textContent = `Cambia password di ${user.name}`;
      passwordForm.hidden = false;
      passwordField.focus();
    }, user.name);
    password.dataset.passwordUser = user.name;
    const revoke = button("Revoca accesso", () => {
      if (window.confirm(`Revocare l'accesso Samba di ${user.name}?`)) request("revoke", {name: user.name});
    }, user.name);
    revoke.classList.add("identity-destructive");
    if (user.linked) {
      const users = element("a", "Password Linux e Samba", "button");
      users.href = "#accounts";
      users.setAttribute("aria-label", `Gestisci password Linux e Samba per ${user.name}`);
      controls.append(users, revoke);
    } else {
      controls.append(password, revoke);
    }
    const edit = element("div", undefined, "identity-permission-edit");
    if (state.primary_by_group) edit.textContent = user.linked ? "Ereditato dai gruppi" : "Account solo Samba";
    else edit.append(select, save);
    policy.append(edit);
    if (user.syncing) policy.append(element("small", "Accesso sospeso. Imposta di nuovo la password Linux.", "field-hint"));
    menu.append(toggle, controls);
    actions.append(menu);
    row.append(name);
    if (withIdentity) row.append(showLinuxIdentity(user));
    row.append(policy, actions);
    for (const cell of row.querySelectorAll("td")) cell.setAttribute("role", "cell");
    return row;
  }

  function render(data) {
    if (!/^[0-9a-f]{64}$/.test(data?.revision) || typeof data.share !== "string" ||
        typeof data.writable !== "boolean" || !Array.isArray(data.users) ||
        data.users.some(user => !/^[a-z][a-z0-9_-]{0,23}$/.test(user.name) || !permissions.has(user.permission) ||
          (user.permission === "groups" && !user.linked))) {
      throw new Error("Risposta utenti non valida.");
    }
    state = data;
    needsReload = false;
    closePassword();
    document.querySelector("#access-share").textContent = data.share;
    document.querySelector("#access-volume").textContent = data.writable
      ? "Volume dati · scrittura verificata"
      : "Volume dati · scrittura indisponibile";
    const identity = document.querySelector("#access-file-identity");
    const shared = data.file_identity === "shared" && typeof data.filesystem_user === "string" && data.filesystem_user;
    identity.textContent = shared ? `Accesso ai file · identità Linux condivisa ${data.filesystem_user}`
      : data.file_identity === "native" ? "Accesso ai file · identità Linux dell’utente autenticato" : "";
    identity.hidden = !identity.textContent;
    document.querySelector("#access-primary-individual").hidden = Boolean(data.primary_by_group);
    document.querySelector("#access-primary-groups").hidden = !data.primary_by_group;
    setup.hidden = data.setup_available !== true || data.writable !== true;
    creation.hidden = !setup.hidden || Boolean(data.primary_by_group);
    const linkPermission = linkForm.elements.permission;
    linkPermission.closest("label").hidden = Boolean(data.primary_by_group);
    if (data.primary_by_group) linkPermission.value = "groups";
    const candidates = Array.isArray(data.linux_candidates) ? data.linux_candidates.filter(user =>
      typeof user?.name === "string" && /^[a-z][a-z0-9_-]{0,23}$/.test(user.name) && Number.isInteger(user.uid)) : [];
    linkForm.elements.name.replaceChildren(...candidates.map(user => {
      const option = element("option", `${user.name} · UID ${user.uid}`);
      option.value = user.name;
      return option;
    }));
    linking.hidden = !setup.hidden || !candidates.length;
    if (!data.users.length) {
      list.replaceChildren(element("p", setup.hidden ? "Nessun utente aggiunto." : "Configura il primo account Samba."));
      return;
    }
    const holder = element("div", undefined, "table-wrap");
    holder.tabIndex = 0;
    const table = element("table", undefined, "identity-table identity-samba-table");
    table.setAttribute("role", "table");
    table.setAttribute("aria-labelledby", "access-list-heading");
    const withIdentity = data.users.some(hasLinuxIdentity);
    const header = element("thead");
    const headings = element("tr");
    headings.setAttribute("role", "row");
    for (const heading of ["Utente", ...(withIdentity ? ["Identità Linux"] : []), "Permesso Samba", "Azioni"]) {
      const cell = element("th", heading);
      cell.scope = "col";
      cell.setAttribute("role", "columnheader");
      headings.append(cell);
    }
    header.append(headings);
    const body = element("tbody");
    body.setAttribute("role", "rowgroup");
    body.append(...data.users.map(user => tableUser(user, withIdentity)));
    table.append(header, body);
    holder.append(table);
    list.replaceChildren(holder);
  }

  function updateControls() {
    const disabled = inFlight || renaming || needsReload;
    reload.disabled = inFlight || renaming;
    for (const control of section.querySelectorAll("input,select,button:not(#access-reload)")) {
      if (renameForm.contains(control)) continue;
      const oldPermission = control.dataset.permission;
      control.disabled = disabled || control.hasAttribute("data-blocked") || (oldPermission !== undefined &&
        control.closest("tr").querySelector("select").value === oldPermission);
    }
    updateRenameControls();
  }

  function updateRenameControls() {
    renameName.disabled = inFlight || renaming || !renameConfig;
    renameButton.disabled = renameName.disabled || renameName.value === renameConfig.values.share_name;
    renameForm.setAttribute("aria-busy", String(renaming));
  }

  async function loadRename() {
    if (!rename.open || renaming) return;
    renameConfig = null;
    renaming = true;
    updateControls();
    renameMessage.textContent = "Lettura del nome…";
    try {
      const config = await configurationRequest("samba");
      if (config.domain !== "samba" || !/^[a-f0-9]{64}$/.test(config.revision) ||
          typeof config.values?.share_name !== "string") throw new Error("Configurazione Samba non disponibile.");
      renameName.value = config.effective?.share_name ?? config.values.share_name;
      if (config.dirty || config.drift || config.pending || config.writable === false) {
        renameMessage.textContent = "Verifica le modifiche in Configura Samba prima di rinominare.";
        return;
      }
      renameConfig = config;
      renameMessage.textContent = "";
    } catch (error) {
      renameMessage.textContent = error.message;
    } finally {
      renaming = false;
      updateControls();
    }
  }

  rename.addEventListener("toggle", loadRename);
  renameName.addEventListener("input", updateRenameControls);
  renameForm.addEventListener("submit", async event => {
    event.preventDefault();
    if (renameButton.disabled || !renameForm.reportValidity()) return;
    const config = renameConfig;
    const name = renameName.value;
    renaming = true;
    updateControls();
    renameMessage.textContent = "Applicazione in corso…";
    let saved = false;
    try {
      const draft = await configurationRequest("samba", "save", {
        revision: config.revision, values: {...config.values, share_name: name},
      });
      saved = true;
      const applied = await configurationRequest("samba", "apply", {revision: draft.revision});
      renameConfig = applied;
      document.querySelector("#access-share").textContent = applied.effective?.share_name ?? applied.values.share_name;
      document.dispatchEvent(new CustomEvent("revival-config-applied", {detail: applied}));
      needsReload = true;
      await request();
      renameMessage.textContent = "Nome della condivisione aggiornato.";
    } catch (error) {
      if (saved || error.status === 409 || !error.status || error.status >= 500) renameConfig = null;
      renameMessage.textContent = saved
        ? `${error.message} Verifica l’applicazione o il ripristino in Configura Samba.`
        : error.status === 409 ? `${error.message} Chiudi e riapri la rinomina per rileggere il nome.` : error.message;
    } finally {
      renaming = false;
      updateControls();
    }
  });

  async function request(action, values) {
    if (inFlight || (action && (renaming || !state || needsReload))) return;
    inFlight = true;
    updateControls();
    message.textContent = "Operazione in corso…";
    message.classList.remove("settings-notice");
    try {
      const endpoint = "/api/access" + (action ? "?action=" + action : "");
      const body = action ? {revision: state.revision, ...values} : undefined;
      render(await window.revivalDashboard.request(endpoint, body));
      if (action === "create") {
        createForm.reset();
        linkForm.reset();
      }
      const results = {create: "Utente aggiunto.", setup: "Samba configurata. Aggiungi o collega il primo utente prima di avviare il servizio.", permission: "Permesso salvato.",
        password: "Password aggiornata.", revoke: "Accesso revocato."};
      message.textContent = values?.identity === "linux" ? "Accesso Samba abilitato." : results[action] ?? "";
    } catch (error) {
      if (error.status === 409 || (state && (!error.status || error.status >= 500))) needsReload = true;
      let detail = error.message;
      if (detail === "samba_restart_unavailable")
        detail = "Samba non può riavviarsi. Verifica lo stato del volume e del servizio, poi riprova.";
      else if (detail === "samba_initial_setup_conflict")
        detail = "La configurazione iniziale non è più disponibile.";
      else if (detail === "samba_initial_setup_unavailable")
        detail = "Configurazione iniziale non confermata. Verifica che il volume sia montato in scrittura.";
      else if (values?.identity === "linux" && detail === "revision_or_account_conflict")
        detail = "Verifica la password Linux e la disponibilità dell’utente.";
      message.textContent = needsReload ? `${detail} Rileggi gli utenti prima di riprovare.` : detail;
      message.classList.add("settings-notice");
    } finally {
      inFlight = false;
      updateControls();
    }
  }

  setup.addEventListener("submit", event => {
    event.preventDefault();
    if (!setup.hidden && !setupSubmit.disabled) request("setup", {});
  });
  linkForm.addEventListener("submit", event => {
    event.preventDefault();
    const {elements} = linkForm;
    const password = readPassword(elements.password);
    if (password === null) return;
    elements.password.value = "";
    request("create", {name: elements.name.value, permission: elements.permission.value, identity: "linux", password});
  });
  createForm.addEventListener("submit", event => {
    event.preventDefault();
    const {elements} = createForm;
    const password = readPassword(elements.password);
    if (password === null) return;
    elements.password.value = "";
    request("create", {name: elements.name.value, permission: elements.permission.value, password});
  });
  passwordForm.addEventListener("submit", event => {
    event.preventDefault();
    if (!passwordAccount) return;
    const password = readPassword(passwordField);
    if (password === null) return;
    passwordField.value = "";
    request("password", {name: passwordAccount, password});
  });
  for (const input of [createForm.elements.password, linkForm.elements.password, passwordField]) {
    input.addEventListener("input", () => input.setCustomValidity(""));
  }
  document.querySelector("#access-password-cancel").addEventListener("click", () => closePassword(true));
  reload.addEventListener("click", () => { request(); loadRename(); });
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view === "access" && detail.administrator) {
      request();
    } else {
      rename.open = false;
      createForm.elements.password.value = "";
      linkForm.elements.password.value = "";
      closePassword();
    }
  });
})();

// Dashboard module: power
(() => {
  const opener = document.querySelector("#power-open");
  const dialog = document.querySelector("#power-dialog");
  const stateLabel = document.querySelector("#power-state");
  const report = document.querySelector("#power-report");
  const choices = document.querySelector("#power-choices");
  const confirmation = document.querySelector("#power-confirmation");
  const heading = document.querySelector("#power-confirm-heading");
  const consequence = document.querySelector("#power-consequence");
  const accept = document.querySelector("#power-confirm");
  const cancel = document.querySelector("#power-cancel");
  const refresh = document.querySelector("#power-refresh");
  const actions = Array.from(choices.querySelectorAll("[data-power-action]"));
  const phases = new Map([
    ["idle", "NAS operativo"], ["queued", "Richiesta in coda"], ["checking", "Controllo delle condizioni di arresto"],
    ["quiescing", "Arresto in preparazione"], ["stopping-services", "Arresto dei servizi"],
    ["unmounting-volumes", "Smontaggio dei volumi"], ["volumes-unmounted", "Volumi smontati"],
    ["rebooting", "Riavvio in corso"], ["safe-poweroff", "Pronto per lo spegnimento manuale"],
    ["error", "Arresto interrotto. Controlla lo stato prima di togliere alimentazione."],
  ]);
  const descriptions = {
    reboot: {
      heading: "Riavvia NAS", confirmation: "Conferma riavvio", accepted: "Riavvio richiesto.",
      consequence: "Il NAS arresta i servizi, smonta i volumi e si riavvia. Le connessioni in corso si interrompono.",
    },
    poweroff: {
      heading: "Spegni NAS", confirmation: "Conferma spegnimento",
      accepted: "Spegnimento richiesto. Verifica sul NAS che l’alimentazione sia stata interrotta.",
      consequence: "Il NAS arresta i servizi, smonta i volumi e richiede lo spegnimento. Le connessioni in corso si interrompono.",
    },
    prepare: {
      heading: "Prepara spegnimento manuale", confirmation: "Conferma preparazione",
      accepted: "Preparazione richiesta. Verifica lo stato da SSH prima di togliere alimentazione.",
      consequence: "Il NAS arresta i servizi e smonta i volumi. Il pannello si disconnette. Da una sessione SSH verifica phase=safe-poweroff con revival-orderly-power status prima di togliere alimentazione.",
    },
  };
  let state = null;
  let selection = null;
  let requested = null;
  let busy = false;

  function render() {
    const ready = ["idle", "error", "safe-poweroff"].includes(state?.phase) &&
      !(requested && state?.boot === requested.boot && state?.phase === "idle");
    for (const button of actions) button.hidden = !ready || state.capabilities[button.dataset.powerAction] !== true;
    choices.hidden = Boolean(selection) || actions.every(button => button.hidden);
    confirmation.hidden = !selection;
    refresh.disabled = busy;
    accept.disabled = busy;
  }

  async function status() {
    if (busy) return;
    busy = true;
    state = null;
    selection = null;
    stateLabel.textContent = "Lettura dello stato…";
    render();
    try {
      const data = await window.revivalDashboard.request("/api/power");
      if (!/^[a-f0-9-]{36}$/.test(data?.boot) || !phases.has(data?.phase) ||
          typeof data?.capabilities?.prepare !== "boolean" || typeof data.capabilities.reboot !== "boolean") {
        throw new Error("Stato di alimentazione non verificabile.");
      }
      state = data;
      stateLabel.textContent = phases.get(data.phase);
      if (data.phase === "error" && typeof data.step === "string" && data.step)
        stateLabel.textContent += ` Fase riportata dal NAS · ${data.step}.`;
      if (requested && data.boot !== requested.boot) {
        if (requested.action === "reboot") {
          report.textContent = "Riavvio verificato tramite il nuovo identificatore di avvio.";
          report.hidden = false;
        }
        requested = null;
      } else if (requested && data.phase === "idle") {
        stateLabel.textContent = "Richiesta in attesa. Rileggi lo stato prima di intervenire.";
      } else if (data.phase === "error") {
        requested = null;
      }
    } catch (error) {
      stateLabel.textContent = error.message;
    } finally {
      busy = false;
      render();
    }
  }

  document.addEventListener("revival-power", () => {
    dialog.showModal();
    status();
  });
  document.querySelector("#power-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => opener.focus());
  refresh.addEventListener("click", status);
  for (const button of actions) button.addEventListener("click", () => {
    if (busy || button.hidden) return;
    selection = button.dataset.powerAction;
    const description = descriptions[selection];
    heading.textContent = description.heading;
    consequence.textContent = description.consequence;
    accept.textContent = description.confirmation;
    render();
    cancel.focus();
  });
  cancel.addEventListener("click", () => {
    const previous = selection;
    selection = null;
    render();
    actions.find(button => button.dataset.powerAction === previous)?.focus();
  });
  accept.addEventListener("click", async () => {
    if (!state || !selection || busy) return;
    const action = selection;
    const boot = state.boot;
    busy = true;
    selection = null;
    state = null;
    render();
    try {
      const data = await window.revivalDashboard.request(`/api/power?action=${action}`, {boot, confirmation: action});
      if (data?.accepted !== true || data.boot !== boot || data.action !== action)
        throw new Error("Risposta di alimentazione non verificabile.");
      requested = {action, boot};
      report.hidden = true;
      stateLabel.textContent = descriptions[action].accepted;
    } catch (error) {
      stateLabel.textContent = `${error.message} Rileggi lo stato prima di riprovare.`;
    } finally {
      busy = false;
      render();
      refresh.focus();
    }
  });
})();

// Dashboard module: remote
(() => {
  const section = document.querySelector("#remote");
  const reload = document.querySelector("#remote-reload");
  const sshForm = document.querySelector("#remote-ssh-form");
  const telnetForm = document.querySelector("#remote-telnet-form");
  const password = telnetForm.elements.password;
  const message = document.querySelector("#remote-message");
  const connection = document.querySelector("#remote-ssh-connect");
  const sshCommand = document.querySelector("#remote-ssh-command");
  const panel = document.querySelector("#remote-trial");
  const deadlineLabel = document.querySelector("#remote-deadline");
  const instructions = document.querySelector("#remote-trial-instructions");
  const trialCommand = document.querySelector("#remote-trial-command");
  const confirm = document.querySelector("#remote-confirm");
  const cancel = document.querySelector("#remote-cancel");
  let state = null;
  let deadline = 0;
  let timer;
  let busy = false;

  const validPort = port => Number.isInteger(port) && port >= 1 && port <= 65535;
  const validAddress = address => typeof address === "string" && /^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$/.test(address) &&
    address.split(".").every(part => Number(part) <= 255 && String(Number(part)) === part) && address !== "0.0.0.0";
  const connect = (address, port) => `ssh -p ${port} root@${address}`;

  function updateTrial() {
    clearTimeout(timer);
    const trial = state?.trial;
    if (!trial) return;
    const seconds = Math.max(0, Math.ceil((deadline - performance.now()) / 1000));
    deadlineLabel.textContent = seconds
      ? `Ripristino automatico tra ${seconds} s senza conferma.`
      : "Finestra scaduta. Rileggi lo stato per verificare il ripristino.";
    trialCommand.hidden = !trialCommand.textContent || !seconds;
    confirm.hidden = trial.enabled || !seconds;
    confirm.disabled = busy;
    cancel.disabled = busy || !seconds;
    if (seconds && !document.hidden && !section.hidden) timer = setTimeout(updateTrial, 1000);
  }

  function controls() {
    section.setAttribute("aria-busy", String(busy));
    reload.disabled = busy;
    sshForm.hidden = !state || Boolean(state.trial);
    sshForm.querySelector("fieldset").disabled = busy;
    sshForm.querySelector("[type=submit]").disabled = busy;
    telnetForm.hidden = state?.telnet.supported !== true;
    telnetForm.querySelector("fieldset").disabled = busy;
    telnetForm.querySelector("[type=submit]").disabled = busy;
    panel.hidden = !state?.trial;
    updateTrial();
  }

  function render(data) {
    if (!/^[a-f0-9]{64}$/.test(data?.revision) || typeof data?.ssh?.enabled !== "boolean" ||
        typeof data.ssh.active !== "boolean" || !validPort(data.ssh.port) ||
        typeof data?.telnet?.supported !== "boolean" || !Object.hasOwn(data, "trial") ||
        (data.trial && (typeof data.trial.enabled !== "boolean" || !validPort(data.trial.port) ||
          !/^[a-f0-9]{32}$/.test(data.trial.token) ||
          !Number.isInteger(data.trial.seconds_left) || data.trial.seconds_left < 0))) {
      throw new Error("Risposta accesso remoto non valida.");
    }
    state = data;
    deadline = performance.now() + (state.trial?.seconds_left ?? 0) * 1000;
    const {ssh, telnet} = state;
    document.querySelector("#remote-ssh-status").textContent = ssh.active
      ? `SSH attivo su ${ssh.address} · porta ${ssh.active_port}`
      : ssh.enabled ? `SSH configurato sulla porta ${ssh.port}, servizio inattivo` : "SSH gestito disabilitato";
    document.querySelector("#remote-recovery").textContent = validPort(ssh.recovery_port)
      ? `Porta di soccorso riservata · ${ssh.recovery_port}.` : "";
    connection.hidden = !ssh.active || !validAddress(ssh.address) || !validPort(ssh.active_port);
    sshCommand.textContent = connection.hidden ? "" : connect(ssh.address, ssh.active_port);
    sshForm.elements.enabled.value = String(ssh.enabled);
    sshForm.elements.port.value = ssh.port;
    const {trial} = state;
    instructions.textContent = trial?.enabled
      ? "Apri una nuova sessione SSH sulla porta di prova. Conferma dalla nuova sessione."
      : "La disabilitazione interrompe l'accesso amministrativo SSH gestito.";
    trialCommand.textContent = trial?.enabled && validAddress(ssh.address)
      ? `${connect(ssh.address, trial.port)}\nprintf '%s\\n' '${JSON.stringify({token: trial.token})}' | revivalctl remote confirm`
      : "";
    document.querySelector("#remote-telnet-policy").hidden = !telnet.supported;
    document.querySelector("#remote-telnet-warning").hidden = !telnet.supported;
    document.querySelector("#remote-telnet-status").textContent = !telnet.supported
      ? "Telnet non disponibile su questo profilo."
      : `${telnet.active ? `Attivo su ${telnet.address} · porta ${telnet.port}` :
        telnet.enabled ? "Configurato, servizio inattivo" : "Disabilitato"} · ${telnet.credential_configured ? "Credenziale presente" : "Credenziale da impostare"}`;
  }

  async function request(action, body) {
    if (busy) return;
    busy = true;
    message.classList.remove("settings-notice");
    message.textContent = action ? "Applicazione…" : "Lettura accesso remoto…";
    controls();
    try {
      render(await window.revivalDashboard.request("/api/remote" + (action ? "?action=" + action : ""), body));
      message.textContent = {
        trial: "Prova SSH avviata.", confirm: "Impostazione SSH salvata.", cancel: "Prova SSH annullata.",
        "telnet-password": "Credenziale Telnet aggiornata.",
      }[action] ?? "";
    } catch (error) {
      if (error.status === 409) state = null;
      message.classList.add("settings-notice");
      message.textContent = error.message;
    } finally {
      busy = false;
      controls();
    }
  }

  reload.addEventListener("click", () => request());
  sshForm.addEventListener("submit", event => {
    event.preventDefault();
    if (!state || state.trial || busy) return;
    const enabled = sshForm.elements.enabled.value === "true";
    const port = sshForm.elements.port.valueAsNumber;
    if (validPort(port)) request("trial", {revision: state.revision, enabled, port});
  });
  confirm.addEventListener("click", () => {
    if (state?.trial?.enabled === false && performance.now() < deadline)
      request("confirm", {token: state.trial.token});
  });
  cancel.addEventListener("click", () => {
    if (state?.trial && performance.now() < deadline) request("cancel", {token: state.trial.token});
  });
  telnetForm.addEventListener("submit", event => {
    event.preventDefault();
    const secret = password.value;
    password.value = "";
    if (state?.telnet.supported && secret) request("telnet-password", {revision: state.revision, password: secret});
  });
  document.querySelector("#remote-copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(sshCommand.textContent);
      message.textContent = "Comando SSH copiato.";
    } catch {
      message.textContent = "Seleziona il comando nel riquadro e copialo.";
    }
  });
  document.addEventListener("visibilitychange", updateTrial);
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view === "remote" && detail.administrator) {
      if (!state) request();
    } else {
      password.value = "";
    }
    updateTrial();
  });
})();

// Dashboard module: sftp
(() => {
  const section = document.querySelector("#sftp");
  const reload = section.querySelector("#sftp-reload");
  const status = section.querySelector("#sftp-status");
  const message = section.querySelector("#sftp-message");
  const endpoint = section.querySelector("#sftp-endpoint");
  const connection = section.querySelector("#sftp-connect");
  const access = section.querySelector("#sftp-access");
  const url = section.querySelector("#sftp-url");
  const command = section.querySelector("#sftp-command");

  const validPort = port => Number.isInteger(port) && port > 0 && port <= 65535;
  const validAddress = address => typeof address === "string" && /^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$/.test(address) &&
    address.split(".").every(part => Number(part) <= 255 && String(Number(part)) === part) && address !== "0.0.0.0";

  function render(sftp, trial, ssh) {
    const supported = sftp?.supported === true && sftp.shared_ssh_listener === true;
    const active = supported && sftp.active === true && validPort(sftp.active_port);
    const enabled = supported && sftp.enabled === true;
    const port = active ? sftp.active_port : sftp?.port;
    const trialPort = sftp?.trial_active_port;
    const trialActive = supported && validPort(trialPort);
    const address = active ? sftp.address : ssh?.address;
    const connectionPort = active ? sftp.active_port : trialActive ? trialPort : null;
    endpoint.hidden = !supported || !validPort(port);
    connection.hidden = !validAddress(address) || !validPort(connectionPort);
    access.hidden = !supported;
    status.dataset.level = active || trialActive ? "info" : "warning";
    if (!supported) {
      status.textContent = sftp?.supported === false
        ? "Sottosistema SFTP assente da questo profilo."
        : "Stato SFTP non disponibile.";
    } else if (active) {
      status.textContent = `In ascolto sulla porta ${port}${trial ? " · prova SSH in corso" : ""}`;
    } else if (trialActive) {
      status.textContent = `In ascolto sulla porta di prova ${trialPort}`;
    } else {
      status.textContent = enabled ? "Abilitato · servizio in ascolto non rilevato" : "Disabilitato con SSH gestito";
    }

    section.querySelector("#sftp-port-label").textContent = active ? "Porta SSH in ascolto" : "Porta SSH configurata";
    section.querySelector("#sftp-port").textContent = endpoint.hidden ? "" : String(port);
    const hostname = typeof sftp?.hostname === "string" ? sftp.hostname : "";
    section.querySelector("#sftp-hostname-row").hidden = !hostname;
    section.querySelector("#sftp-hostname").textContent = hostname;
    section.querySelector("#sftp-trial-row").hidden = !trialActive;
    section.querySelector("#sftp-trial-port").textContent = trialActive ? String(trialPort) : "";
    url.textContent = connection.hidden ? "" : `sftp://${address}:${connectionPort}`;
    command.textContent = connection.hidden ? "" : `sftp -P ${connectionPort} root@${address}`;

    const keyOnly = sftp?.authentication === "key";
    const isolatedAccounts = sftp?.isolated_accounts_supported === true;
    section.querySelector("#sftp-authentication").textContent = keyOnly ? "Chiave SSH" : "Modalità non rilevata";
    section.querySelector("#sftp-isolation").textContent = isolatedAccounts ? "Supportati" : "Non disponibili";
    section.querySelector("#sftp-account-policy").textContent = keyOnly && !isolatedAccounts
      ? "Questo indirizzo usa la chiave SSH dell’amministratore."
      : "";
    const sessions = sftp?.sessions;
    const haveSessions = Number.isSafeInteger(sessions) && sessions >= 0;
    section.querySelector("#sftp-sessions-row").hidden = !haveSessions;
    section.querySelector("#sftp-sessions").textContent = haveSessions ? String(sessions) : "";
  }

  async function load() {
    if (reload.disabled) return;
    reload.disabled = true;
    section.setAttribute("aria-busy", "true");
    render(null);
    status.textContent = "Lettura dello stato…";
    message.textContent = "";
    try {
      const {sftp, trial, ssh} = await window.revivalDashboard.request("/api/remote");
      render(sftp, trial, ssh);
    } catch (error) {
      render(null);
      message.textContent = error.message;
    } finally {
      reload.disabled = false;
      section.removeAttribute("aria-busy");
    }
  }

  function bindCopy(id, value, copied) {
    section.querySelector(id).addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(value.textContent);
        message.textContent = copied;
      } catch {
        message.textContent = "Seleziona il testo nel riquadro e copialo.";
      }
    });
  }

  bindCopy("#sftp-copy-url", url, "Indirizzo SFTP copiato.");
  bindCopy("#sftp-copy-command", command, "Comando SFTP copiato.");
  reload.addEventListener("click", load);
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view === "sftp" && detail.administrator) load();
  });
})();

// Dashboard module: sftp
(() => {
  const section = document.querySelector("#sftp");
  const find = id => section.querySelector("#sftp-data-" + id);
  const workspace = section.querySelector("#sftp-data");
  const admin = section.querySelector("#sftp-admin");
  const reload = section.querySelector("#sftp-reload");
  const form = find("form");
  const port = find("port");
  const editor = find("editor");
  const endpoint = "/api/sftp-data";
  const permissions = new Map([
    ["", "Nessun accesso"], ["read", "Sola lettura"], ["write", "Lettura e scrittura"],
  ]);
  const shareName = /^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$/;
  const maxFolders = 16;
  const maxGroups = 16;
  const maxAccounts = 32;
  const uncertainState = new Set(["unknown_account_or_group", "stop_unconfirmed", "sftp_previous_restart_failed", "sftp_restore_failed"]);
  const portErrors = new Map([
    ["invalid_sftp_port", "Inserisci una porta intera da 1024 a 65535."],
    ["sftp_port_reserved", "Porta riservata a SSH amministrativo o di soccorso. Scegli un’altra porta per i dati."],
    ["sftp_port_in_use", "Un altro servizio usa questa porta. Scegli un’altra porta per i dati."],
  ]);
  const errors = new Map([
    ["invalid_sftp_policy", "Verifica gli utenti, i percorsi e i permessi SFTP."],
    ["unknown_account_or_group", "Un utente o gruppo non è più disponibile."],
    ["sftp_requires_volume_and_account", "Per avviare SFTP servono il volume dati montato, cartelle esistenti e almeno un utente abilitato con accesso."],
    ["sftp_port_check_unavailable", "Impossibile verificare la disponibilità della porta SFTP dati. Ricarica lo stato e riprova."],
    ["sftp_busy", "È in corso un’altra operazione SFTP. Riprova tra poco."],
    ["stop_unconfirmed", "Impossibile confermare l’arresto di SFTP."],
    ["sftp_start_failed", "Impossibile avviare SFTP con la configurazione richiesta."],
    ["sftp_save_failed", "Impossibile salvare la configurazione. È stata ripristinata quella precedente."],
    ["sftp_previous_restart_failed", "Impossibile riavviare SFTP con la configurazione precedente."],
    ["sftp_restore_failed", "Impossibile confermare il ripristino di SFTP."],
  ]);
  let state;
  let draft;
  let edit;
  let loading = false;
  let saving = false;
  let reloadRequired = false;

  function node(tag, label, cssClass) {
    const element = document.createElement(tag);
    if (label !== undefined) element.textContent = label;
    if (cssClass) element.className = cssClass;
    return element;
  }

  function folderValid(path) {
    return typeof path === "string" && (path === "" || (new TextEncoder().encode(path).length <= 255 &&
      path.split("/").every(part => /^[a-z0-9 ._'()\-\u0080-\u{10ffff}]+$/iu.test(part) &&
        !part.startsWith(" ") && !part.endsWith(" ") && part !== "." && part !== "..")));
  }

  function validId(id) {
    return Number.isSafeInteger(id) && id > 0;
  }

  function validPort(value) {
    return Number.isInteger(value) && value >= 1024 && value <= 65535;
  }

  function validIdentity(entry, field) {
    return validId(entry?.[field]) && typeof entry.name === "string" && entry.name.length > 0;
  }

  function validAddress(address) {
    return typeof address === "string" && /^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$/.test(address) &&
      address.split(".").every(part => Number(part) <= 255 && String(Number(part)) === part) && address !== "0.0.0.0";
  }

  function verified(result) {
    if (result?.supported === false) return;
    if (result?.supported !== true || !/^[a-f0-9]{64}$/.test(result.revision) ||
        typeof result.enabled !== "boolean" || typeof result.active !== "boolean" ||
        typeof result.available !== "boolean" || !validPort(result.port) || result.authentication !== "password" ||
        (Object.hasOwn(result, "active_port") && (result.active ? !validPort(result.active_port) : result.active_port !== null)) ||
        !Array.isArray(result.accounts) || !result.accounts.every(account =>
          validIdentity(account, "uid") && typeof account.enabled === "boolean" && typeof account.locked === "boolean") ||
        !Array.isArray(result.groups) || !result.groups.every(group => validIdentity(group, "gid")) ||
        !Array.isArray(result.shares) || result.shares.length > maxFolders || !result.shares.every(share =>
          typeof share?.name === "string" && shareName.test(share.name) && folderValid(share.directory) &&
          Array.isArray(share.groups) && share.groups.length <= maxGroups && share.groups.every(group =>
            validId(group?.gid) && group.permission !== "" && permissions.has(group.permission)))) {
      throw new Error("Risposta della configurazione SFTP non valida.");
    }
    return result;
  }

  function policy(snapshot) {
    const listener = Object.hasOwn(snapshot, "active_port") ? {port: snapshot.port} : {};
    return {enabled: snapshot.enabled, ...listener, accounts: snapshot.accounts.filter(account => account.enabled)
      .map(account => account.uid).sort((a, b) => a - b), shares: snapshot.shares};
  }

  function modified() {
    return Boolean(state && draft && JSON.stringify(draft) !== JSON.stringify(policy(state)));
  }

  function prerequisite() {
    if (!draft.shares.length) return "Aggiungi almeno una cartella e assegna l’accesso a un gruppo Linux.";
    const accounts = state.accounts.filter(account => draft.accounts.includes(account.uid) && !account.locked);
    if (!accounts.length) return "Abilita almeno un utente Linux con una password configurata.";
    const granted = new Set(draft.shares.flatMap(share => share.groups.map(group => group.gid)));
    const groups = state.groups.filter(group => granted.has(group.gid));
    if (groups.every(group => Array.isArray(group.members)) &&
        !groups.some(group => accounts.some(account => group.members.includes(account.name)))) {
      return "Assegna una cartella a un gruppo di cui fa parte un utente abilitato.";
    }
    if (!state.available) return "Per avviare il servizio servono il volume dati montato e gli account Linux disponibili.";
    return "";
  }

  function controls() {
    if (!draft) return;
    const busy = saving || loading;
    find("enable").disabled = busy;
    port.disabled = busy || !Object.hasOwn(draft, "port");
    find("add").disabled = busy || draft.shares.length >= maxFolders || state.groups.length === 0;
    find("save").disabled = busy || reloadRequired || !modified() || (!port.disabled && !validPort(draft.port));
    find("reset").disabled = busy || (!modified() && !reloadRequired);
    const requirement = prerequisite();
    const hint = find("prerequisite");
    hint.hidden = !requirement;
    if (hint.textContent !== requirement) hint.textContent = requirement;
    form.setAttribute("aria-busy", String(busy));
    for (const input of find("accounts").querySelectorAll("input")) {
      input.disabled = busy || (!input.checked && (input.dataset.locked === "true" || draft.accounts.length >= maxAccounts));
    }
    for (const button of find("shares").querySelectorAll("button")) button.disabled = busy;
  }

  function changed() {
    find("message").textContent = reloadRequired
      ? "La configurazione è da ricaricare. Usa Annulla modifiche."
      : modified() ? "Modifiche da salvare." : "";
    controls();
  }

  function showPortError(message) {
    find("port-message").textContent = message;
    if (message) port.setAttribute("aria-invalid", "true");
    else port.removeAttribute("aria-invalid");
  }

  function renderAccounts() {
    const list = find("accounts");
    list.replaceChildren();
    find("accounts-empty").hidden = state.accounts.length > 0;
    for (const account of state.accounts) {
      const row = node("li");
      const label = node("label", undefined, "sftp-data-toggle");
      const input = node("input");
      input.type = "checkbox";
      input.checked = draft.accounts.includes(account.uid);
      input.dataset.locked = String(account.locked);
      input.addEventListener("change", () => {
        draft.accounts = input.checked ? [...draft.accounts, account.uid].sort((a, b) => a - b)
          : draft.accounts.filter(uid => uid !== account.uid);
        changed();
      });
      label.append(input, node("span", account.name));
      row.append(label);
      if (account.locked) {
        const note = node("small", "Password Linux indisponibile");
        note.id = "sftp-data-locked-" + account.uid;
        input.setAttribute("aria-describedby", note.id);
        row.append(note);
      }
      list.append(row);
    }
  }

  function rowButton(label, share, handler) {
    const button = node("button", label, "button");
    button.type = "button";
    button.setAttribute("aria-label", label + " " + share.name);
    button.addEventListener("click", () => handler(button));
    return button;
  }

  function focusEdit(index) {
    const target = find("shares").querySelector(`[data-editor-index="${index}"]`) ?? find("add");
    if (target.disabled) find("reset").focus();
    else target.focus();
  }

  function renderFolders() {
    const list = find("shares");
    const names = new Map(state.groups.map(group => [group.gid, group.name]));
    list.replaceChildren();
    find("shares-empty").hidden = draft.shares.length > 0;
    find("shares-wrap").hidden = draft.shares.length === 0;
    draft.shares.forEach((share, index) => {
      const row = node("tr");
      row.setAttribute("role", "row");
      const name = node("th", share.name);
      name.scope = "row";
      name.setAttribute("role", "rowheader");
      const directory = node("td", share.directory || "Intero volume dati");
      directory.dataset.label = "Cartella";
      const groups = node("td");
      groups.dataset.label = "Gruppi";
      for (const group of share.groups) {
        groups.append(node("small", `${names.get(group.gid) ?? "Gruppo " + group.gid} · ${permissions.get(group.permission)}`));
      }
      const cell = node("td");
      const buttons = node("div", undefined, "settings-toolbar");
      const modify = rowButton("Modifica", share, opener => openEditor(index, opener));
      modify.dataset.editorIndex = String(index);
      modify.setAttribute("aria-haspopup", "dialog");
      buttons.append(modify, rowButton("Rimuovi", share, () => {
        draft.shares.splice(index, 1);
        renderFolders();
        changed();
        focusEdit(index);
      }));
      cell.append(buttons);
      for (const item of [directory, groups, cell]) item.setAttribute("role", "cell");
      row.append(name, directory, groups, cell);
      list.append(row);
    });
  }

  function applySnapshot(snapshot) {
    const wasHidden = workspace.hidden;
    state = snapshot;
    draft = snapshot ? policy(structuredClone(snapshot)) : undefined;
    reloadRequired = false;
    workspace.hidden = !state;
    section.querySelector("#sftp-isolation-row").hidden = Boolean(state);
    if (!state) {
      admin.open = true;
      return;
    }
    if (wasHidden) admin.open = false;
    const marker = find("state");
    marker.dataset.active = String(state.active);
    marker.textContent = state.active ? "In ascolto" : !state.enabled ? "Disattivato"
      : state.available ? "Abilitato · servizio in ascolto non rilevato" : "In attesa del volume dati o degli utenti Linux";
    const activePort = state.active ? state.active_port ?? state.port : null;
    find("saved-port").textContent = String(state.port);
    find("active-port").textContent = activePort === null ? "Servizio fermo" : String(activePort);
    const connected = state.active && validAddress(state.address);
    find("connection").hidden = !connected;
    find("address").textContent = connected ? `sftp://${state.address}:${activePort}/` : "";
    find("enable").checked = draft.enabled;
    port.value = state.port;
    showPortError("");
    find("message").textContent = "";
    renderAccounts();
    renderFolders();
    controls();
  }

  async function load(discard = false) {
    if (!window.revivalDashboard.hasNativeSession() || saving || loading || editor.open ||
        (!discard && (modified() || reloadRequired))) return;
    loading = true;
    controls();
    find("load-status").textContent = "";
    try {
      applySnapshot(verified(await window.revivalDashboard.request(endpoint)));
    } catch (error) {
      applySnapshot(undefined);
      if (error.status !== 404) find("load-status").textContent = errors.get(error.message) ?? error.message;
    } finally {
      loading = false;
      controls();
    }
  }

  function openEditor(index, opener) {
    edit = {index, opener};
    const selected = draft.shares[index];
    find("editor-heading").textContent = selected ? "Modifica " + selected.name : "Aggiungi cartella";
    find("name").value = selected?.name ?? "";
    find("directory").value = selected?.directory ?? "";
    find("root").checked = Boolean(selected && !selected.directory);
    find("directory").disabled = find("root").checked;
    const rules = new Map(selected?.groups.map(group => [group.gid, group.permission]));
    const names = new Map(state.groups.map(group => [group.gid, group.name]));
    for (const gid of rules.keys()) {
      if (!names.has(gid)) names.set(gid, "Gruppo " + gid);
    }
    const fields = find("group-fields");
    fields.replaceChildren();
    for (const [gid, name] of names) {
      const row = node("div");
      const label = node("label", name);
      const select = node("select");
      select.id = label.htmlFor = "sftp-data-group-" + gid;
      select.dataset.gid = gid;
      for (const [value, text] of permissions) {
        const option = node("option", text);
        option.value = value;
        select.append(option);
      }
      select.value = rules.get(gid) ?? "";
      row.append(label, select);
      fields.append(row);
    }
    find("editor-message").textContent = "";
    editor.showModal();
    find("name").focus();
  }

  find("enable").addEventListener("change", () => {
    draft.enabled = find("enable").checked;
    changed();
  });
  port.addEventListener("input", () => {
    draft.port = port.valueAsNumber;
    showPortError(validPort(draft.port) ? "" : portErrors.get("invalid_sftp_port"));
    changed();
  });
  find("add").addEventListener("click", event => openEditor(draft.shares.length, event.currentTarget));
  find("root").addEventListener("change", () => { find("directory").disabled = find("root").checked; });
  find("cancel").addEventListener("click", () => editor.close());
  editor.addEventListener("close", () => {
    if (edit?.opener.isConnected && !edit.opener.disabled) edit.opener.focus();
    else focusEdit(edit?.index);
    edit = undefined;
  });
  find("editor-form").addEventListener("submit", event => {
    event.preventDefault();
    if (!edit) return;
    const name = find("name").value;
    const root = find("root").checked;
    const directory = root ? "" : find("directory").value;
    const groups = Array.from(find("group-fields").querySelectorAll("select")).filter(select => select.value)
      .map(select => ({gid: Number(select.dataset.gid), permission: select.value})).sort((a, b) => a.gid - b.gid);
    const feedback = find("editor-message");
    if (!shareName.test(name) || (!root && !directory) || !folderValid(directory)) {
      feedback.textContent = "Verifica il nome e il percorso relativo al volume dati.";
    } else if (draft.shares.some((share, i) => i !== edit.index && share.name.toLowerCase() === name.toLowerCase())) {
      feedback.textContent = "Esiste già una cartella con questo nome SFTP.";
    } else if (!groups.length || groups.length > maxGroups) {
      feedback.textContent = `Assegna l’accesso ad almeno un gruppo, fino a ${maxGroups}.`;
    } else {
      draft.shares[edit.index] = {name, directory, groups};
      renderFolders();
      changed();
      editor.close();
    }
  });
  find("reset").addEventListener("click", () => {
    if (reloadRequired) load(true);
    else applySnapshot(state);
  });
  find("copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(find("address").textContent);
      find("message").textContent = "Indirizzo SFTP copiato.";
    } catch {
      find("message").textContent = "Seleziona l’indirizzo e copialo.";
    }
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (find("save").disabled) return;
    saving = true;
    let focusPort = false;
    showPortError("");
    controls();
    find("message").textContent = "Salvataggio in corso…";
    try {
      const result = await window.revivalDashboard.request(endpoint + "?action=save", {revision: state.revision, ...draft});
      reloadRequired = true;
      const snapshot = verified(result);
      if (!snapshot) throw new Error("Risposta della configurazione SFTP non valida.");
      applySnapshot(snapshot);
      find("message").textContent = "Configurazione SFTP salvata.";
    } catch (error) {
      const code = error.code ?? error.message;
      if (portErrors.has(code)) {
        find("message").textContent = "";
        showPortError(portErrors.get(code));
        focusPort = true;
      } else {
        const needsRefresh = uncertainState.has(code);
        if (!error.status || (error.status === 409 && code !== "sftp_busy") || needsRefresh) reloadRequired = true;
        if (reloadRequired) {
          const marker = find("state");
          marker.dataset.active = "false";
          marker.textContent = "Stato da rileggere";
          find("active-port").textContent = "Da rileggere";
          find("connection").hidden = true;
          find("address").textContent = "";
        }
        const refreshNotice = "La configurazione è da ricaricare. Usa Annulla modifiche.";
        find("message").textContent = needsRefresh ? `${errors.get(code)} ${refreshNotice}`
          : reloadRequired ? refreshNotice : errors.get(code) ?? error.message;
      }
    } finally {
      saving = false;
      controls();
      if (focusPort) port.focus();
    }
  });
  reload.addEventListener("click", () => load());
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view === "sftp" && detail.administrator) load();
  });
})();

// Dashboard module: layout
(() => {
  const section = document.querySelector("#layout");
  const reload = document.querySelector("#layout-reload");
  const raidInventory = document.querySelector("#layout-raid");
  const arrays = document.querySelector("#layout-arrays");
  const registered = document.querySelector("#layout-registered");
  const volumes = document.querySelector("#layout-registered-volumes");
  const recoverySection = document.querySelector("#layout-recovery");
  const bootRecovery = document.querySelector("#layout-boot-recovery");
  const mdRecovery = document.querySelector("#layout-md-recovery");
  const recoveries = document.querySelector("#layout-recovery-actions");
  const recoveryRejoin = document.querySelector("#layout-recovery-rejoin");
  const replacementHelp = document.querySelector("#layout-replacement-help");
  const replacementTrigger = document.querySelector("#layout-replacement-help-open");
  replacementTrigger.addEventListener("click", () => {
    replacementTrigger.focus({preventScroll: true});
    replacementHelp.showModal();
  });
  recoveryRejoin.addEventListener("click", () => {
    const action = arrays.querySelector("button[data-rejoin-array]");
    if (!action) return;
    action.closest("details").open = true;
    action.focus();
  });
  const inventory = document.querySelector("#layout-disks");
  const inspection = document.querySelector("#layout-inspection");
  const existing = document.querySelector("#layout-existing");
  const existingNote = document.querySelector("#layout-existing-note");
  const volumeAccessLinks = element("div", undefined, "settings-toolbar");
  for (const [route, label] of [
    ["accounts", "Utenti e gruppi Linux"], ["access", "Utenti Samba"], ["settings/samba", "Samba (SMB)"],
  ]) {
    const link = element("a", label, "button");
    link.href = `#${route}`;
    link.dataset.route = route;
    volumeAccessLinks.append(link);
  }
  volumeAccessLinks.hidden = true;
  existing.append(volumeAccessLinks);
  const mountAction = document.querySelector("#layout-mount-action");
  const options = document.querySelector("#layout-options");
  const admission = document.querySelector("#layout-admission");
  const unavailable = element("details", undefined, "layout-unavailable");
  unavailable.hidden = true;
  document.querySelector("#layout-controller-heading").after(unavailable);
  const form = document.querySelector("#layout-form");
  const choices = document.querySelector("#layout-choices");
  const volumeNameField = document.querySelector("#layout-volume-name-field");
  const volumeName = document.querySelector("#layout-volume-name");
  const volumeFormatDialog = document.querySelector("#layout-volume-format");
  const volumeFormatForm = document.querySelector("#layout-volume-format-form");
  const volumeFormatHeading = document.querySelector("#layout-volume-format-heading");
  const volumeFormatTarget = document.querySelector("#layout-volume-format-target");
  const volumeFormatProfile = document.querySelector("#layout-volume-format-profile");
  const volumeFormatMedia = document.querySelector("#layout-volume-format-media");
  const volumeFormatCheck = document.querySelector("#layout-volume-format-check");
  const selection = document.querySelector("#layout-selection");
  const selectionSummary = document.querySelector("#layout-selection-summary");
  const partitionField = document.querySelector("#layout-partition-field");
  const partitions = document.querySelector("#layout-partition");
  const formatOptions = document.querySelector("#layout-format-options");
  const formatProfile = document.querySelector("#layout-format-profile");
  const mediaField = document.querySelector("#layout-media-field");
  const mediaCheck = document.querySelector("#layout-media-check");
  const next = form.querySelector("[type=submit]");
  const preview = document.querySelector("#layout-preview");
  const planDetails = document.querySelector("#layout-plan");
  const commit = document.querySelector("#layout-commit");
  const confirmationField = document.querySelector("#layout-confirm-code");
  const confirmationLabel = document.querySelector("#layout-confirm-label");
  const phrase = document.querySelector("#layout-confirmation");
  const commitButton = document.querySelector("#layout-commit-button");
  const message = document.querySelector("#layout-message");
  const firstVolumeMode = "create-primary-raid1";
  const modeLabels = new Map([
    [firstVolumeMode, ["Crea il volume dati principale", "Registra il RAID1 di due dischi come volume Dati. Dopo il montaggio potrai configurare gli accessi."]],
    ["format-managed", ["Formatta il volume", "Ricrea ext4 sui membri attuali. I file e i permessi delle cartelle verranno cancellati."]],
    ["recreate-managed", ["Ricrea il RAID1", "Scegli i due membri del nuovo RAID1. I dati dei dischi selezionati verranno cancellati."]],
    ["raid1-pair", ["Prepara una coppia RAID1", "Crea RAID1 ed ext4 sui due dischi e ferma l’array. Per usarlo come volume serve ancora l’adozione."]],
    ["single-ext4", ["Prepara un disco singolo", "Un disco SATA senza partizioni. Crea una partizione e un filesystem ext4."]],
    ["format-partition", ["Formatta una partizione libera", "Una partizione GPT priva di firme. La tabella delle partizioni viene conservata."]],
    ["partition-only", ["Crea solo una partizione", "Un disco SATA senza partizioni. Crea una tabella GPT e una partizione."]],
  ]);
  const volumeProfiles = new Map([
    ["create-raid1-2", ["RAID1 · 2 membri", "Registra un volume aggiuntivo distinto da Dati. Tollera un guasto."]],
    ["create-raid1-3", ["RAID1 · 3 membri", "Mantiene tre copie dei dati. Tollera due guasti."]],
    ["create-raid1-4", ["RAID1 · 4 membri", "Mantiene quattro copie dei dati. Tollera tre guasti."]],
    ["create-raid10-4", ["RAID10 · 4 membri", "Distribuisce e replica i dati. Tollera almeno un guasto."]],
    ["create-raid5-3", ["RAID5 · 3 membri", "Usa l’equivalente di un disco per la parità. Tollera un guasto."]],
    ["create-raid5-4", ["RAID5 · 4 membri", "Usa l’equivalente di un disco per la parità. Tollera un guasto."]],
    ["create-raid6-4", ["RAID6 · 4 membri", "Usa l’equivalente di due dischi per la parità. Tollera due guasti."]],
    ["create-raid0-2", ["RAID0 · 2 membri", "Distribuisce i dati senza ridondanza. Un guasto rende il volume indisponibile."]],
    ["create-raid0-3", ["RAID0 · 3 membri", "Distribuisce i dati senza ridondanza. Un guasto rende il volume indisponibile."]],
    ["create-raid0-4", ["RAID0 · 4 membri", "Distribuisce i dati senza ridondanza. Un guasto rende il volume indisponibile."]],
  ]);
  const mountLabels = new Map([["unmount-managed", "Smonta volume"], ["mount-managed", "Monta volume"]]);
  const volumeMounts = new Map([["unmount-volume", "Smonta"], ["mount-volume", "Monta"]]);
  const volumeActions = new Map([...volumeMounts, ["format-volume", "Formatta"], ["recreate-volume", "Ricrea RAID"]]);
  const rejoinMode = "rejoin-member";
  const assembleMode = "assemble-degraded";
  const replaceMode = "replace-member";
  const prepareMode = "prepare-replacement";
  const reconcileMode = "reconcile-replacement";
  const recoveryActions = new Map([
    [rejoinMode, ["Reintegro del membro originale", "Conferma reintegro", "Richiesta di reintegro accettata"]],
    [assembleMode, ["Assemblaggio degradato", "Conferma assemblaggio", "RAID assemblato in sola lettura"]],
    [replaceMode, ["Sostituzione del membro", "Conferma sostituzione", "Richiesta di sostituzione accettata"]],
    [prepareMode, ["Preparazione del ricambio", "Conferma preparazione ricambio", "Partizione di ricambio preparata"]],
    [reconcileMode, ["Verifica sostituzione", "Conferma verifica", "Verifica sostituzione completata"]],
  ]);
  const arrayIdentity = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
  const formatLabels = new Map([["quick", "Rapida · inizializzazione ext4 rinviata"], ["thorough", "Completa · strutture ext4 inizializzate subito"]]);
  const slowPhases = new Set(["synchronizing", "formatting"]);
  const protectionLabels = new Map([
    ["identity_unavailable", "Identità del disco non disponibile. Rileggi l’inventario prima di selezionarlo."],
    ["raid_personality_unavailable", "Il kernel in uso non supporta questo livello RAID."],
    ["system", "Disco di sistema"], ["mounted", "Filesystem montato"],
    ["outside_internal_sata", "Dispositivo fuori dal controller SATA interno"],
    ["in_use_or_unverified", "Disco in uso o identità non verificata"],
    ["inventory_unverified", "Inventario incompleto"],
    ["existing_data_policy", "Volume dati già gestito da Revival"],
    ["active_md_or_swap", "RAID o swap in uso"], ["state_unverified", "Stato di sistema non verificato"],
    ["partition_tools_unavailable", "Strumenti di preparazione indisponibili"],
    ["filesystem_tools_unavailable", "Strumenti ext4 indisponibili"], ["raid_tools_unavailable", "Strumenti RAID indisponibili"],
    ["insufficient_candidates", "Nessun disco o partizione idonei con l’inventario attuale."],
    ["incompatible_sector_sizes", "I dischi del RAID devono avere settori logici della stessa dimensione."],
    ["primary_setup_unavailable", "Il volume dati principale richiede due dischi liberi, strumenti di montaggio e un registro senza altri volumi. Rileggi l’inventario prima di procedere."],
    ["thermal_readiness_required", "Attiva il monitoraggio termico prima della sincronizzazione del RAID."],
    ["managed_recovery_required", "Serve una verifica dopo un intervento incompleto sul volume."],
    ["managed_member_identity_required", "Per aggiornare l’identità dei dischi, rimonta e smonta il volume."],
    ["managed_member_geometry_unsupported", "La geometria dei membri permette di rimontare il volume. Per prepararlo serve una geometria supportata."],
    ["managed_tools_unavailable", "Strumenti di gestione del volume indisponibili."],
    ["managed_unmount_required", "Smonta il volume per formattarlo o ricreare il RAID."],
    ["managed_not_mounted", "Il volume non risulta montato."],
  ]);
  let state = null;
  let candidate = null;
  let expires = 0;
  let expiryTimer;
  let jobTimer;
  let job = null;
  let active = false;
  let entry = 0;
  let busy = false;
  let reading;
  let renderedInventory;
  let renderedRecoveries;
  let renderedArrays;

  const actionName = mode => mode === "enable-bbl" ? "Abilitazione del registro settori difettosi RAID1" : recoveryActions.get(mode)?.[0] ??
    modeLabels.get(mode)?.[0] ?? volumeProfiles.get(mode)?.[0] ?? mountLabels.get(mode) ??
      volumeActions.get(mode) ?? "Preparazione disco";
  const protectedReason = reason => protectionLabels.get(reason) ?? "Requisiti di preparazione da verificare";
  const selectedMode = () => state?.choices.find(choice => choice.mode === choices.querySelector("input:checked")?.value);
  const selectedDisks = () => Array.from(selection.querySelectorAll("input:checked"), item => item.value);
  const diskById = id => state?.disks.find(disk => disk.id === id);
  const runningJob = item => Boolean(item && !["prepared", "partial"].includes(item.phase));
  const rebuilding = () => Array.isArray(state?.arrays) && state.arrays.some(array =>
    ["recover", "resync"].includes(array.sync_action));

  const restoring = () => Array.isArray(state?.boot_recovery) && state.boot_recovery.some(item => item?.active === true);

  function inspectStorageDisk(id) {
    if (!active || busy || !window.revivalDashboard.canRead() || state?.schema !== 1 ||
        typeof id !== "string" || !/^[a-f0-9]{64}$/.test(id) || !diskById(id) ||
        !/^[a-f0-9]{64}$/.test(state.revision)) return false;
    request("inspect", {revision: state.revision, disk: id});
    return true;
  }
  window.revivalDashboard.inspectStorageDisk = inspectStorageDisk;

  function watchJob(delay = slowPhases.has(job?.phase) || restoring() || rebuilding() ? 12000 : 4000) {
    clearTimeout(jobTimer);
    if (active && !candidate && window.revivalDashboard.canRead() && (runningJob(job) || restoring() || rebuilding()))
      jobTimer = setTimeout(() => request(undefined, undefined, true), delay);
  }

  function capacity(value) {
    if (!Number.isFinite(value) || value < 0) return "n.d.";
    if (value >= 1073741824) return measurement(value, "GiB", 1073741824);
    if (value >= 1048576) return measurement(value, "MiB", 1048576);
    return measurement(value, "B");
  }

  function details(rows) {
    const list = element("dl", undefined, "layout-grid");
    for (const [label, value] of rows) {
      const item = element("div");
      item.append(element("dt", label), element("dd", value));
      list.append(item);
    }
    return list;
  }

  function inventoryIcon(kind) {
    const icon = element("span", undefined, `layout-icon layout-icon-${kind}`);
    icon.setAttribute("aria-hidden", "true");
    return icon;
  }

  const raidStates = new Map([
    ["active", "Attivo"], ["active-idle", "Attivo"], ["clean", "Sincronizzato"],
    ["readonly", "Sola lettura"], ["read-auto", "Sola lettura fino alla prima scrittura"],
    ["write-pending", "Scrittura in attesa"], ["inactive", "Inattivo"], ["clear", "Inattivo"],
    ["suspended", "Sospeso"],
  ]);
  const raidSync = new Map([
    ["idle", "Nessuna operazione"], ["check", "Verifica"], ["repair", "Riparazione"],
    ["resync", "Risincronizzazione"], ["recover", "Ricostruzione"], ["reshape", "Riconfigurazione"],
    ["frozen", "Sospesa"],
  ]);
  const memberStates = new Map([
    ["in_sync", "Sincronizzato"], ["spare", "Di riserva"], ["faulty", "Guasto"],
    ["blocked", "Bloccato"], ["write_mostly", "Scrittura prevalente"], ["replacement", "In sostituzione"],
    ["want_replacement", "Da sostituire"], ["write_error", "Errore di scrittura"],
  ]);
  const deviceLabel = value => typeof value === "string" && value ? (value.startsWith("/") ? value : `/dev/${value}`) : "n.d.";

  function renderArray(array, open, activeJob) {
    const item = element("details", undefined, "layout-array");
    const device = deviceLabel(array.device);
    item.dataset.array = array.uuid || device;
    item.open = open.has(item.dataset.array);
    const level = typeof array.level === "string" && array.level ? array.level.toUpperCase() : "RAID";
    const stateLabel = raidStates.get(array.state) ?? array.state ?? "n.d.";
    let mounted = typeof array.mounted === "boolean" ? (array.mounted ? "Montato" : "Smontato") : "Montaggio n.d.";
    if (array.mounted === true && array.state === "readonly") mounted = "Montato in sola lettura";
    const degraded = array.degraded > 0;
    const count = Number.isInteger(array.member_count) ? `${array.member_count} ${array.member_count === 1 ? "membro previsto" : "membri previsti"}` : "";
    const sync = raidSync.get(array.sync_action) ?? array.sync_action ?? "n.d.";
    const summary = element("summary", undefined, "layout-array-summary");
    const name = element("span", undefined, "layout-inventory-name");
    name.append(inventoryIcon("array"), element("strong", `${level} · ${device}`));
    const status = element("span", undefined, "layout-array-status");
    if (count) status.append(element("span", count));
    status.append(element("span", mounted));
    if (degraded) status.append(element("strong", "Degradato", "layout-protected"));
    const warning = bblWarning(array);
    if (warning) status.append(element("strong", warning, "layout-protected"));
    if (array.sync_action && array.sync_action !== "idle") status.append(element("span", sync));
    summary.append(name, status);
    const content = element("div", undefined, "layout-array-details");
    const mounts = Array.isArray(array.mountpoints) ? array.mountpoints.filter(path => typeof path === "string" && path) : [];
    const fields = [["Stato del RAID", raidLabel(stateLabel, warning)], ["Sincronizzazione", sync]];
    if (Number.isInteger(array.degraded)) fields.push(["Membri mancanti", String(array.degraded)]);
    if (mounts.length) fields.push([mounts.length === 1 ? "Punto di montaggio" : "Punti di montaggio", mounts.join(" · ")]);
    if (array.uuid) fields.push(["UUID", array.uuid]);
    const facts = details(fields);
    if (array.uuid) facts.lastElementChild.classList.add("layout-array-uuid");
    content.append(facts);
    if (array.mountpoints_truncated) content.append(element("p", "Elenco dei punti di montaggio parziale.", "field-hint"));
    if (Array.isArray(array.members) && array.members.length) {
      const members = element("ul", undefined, "layout-array-members");
      members.setAttribute("aria-label", "Membri del RAID");
      for (const member of array.members) {
        const reported = typeof member.state === "string" ? member.state.split(",").map(value => value.trim()).filter(Boolean) : [];
        const description = reported.map(value => memberStates.get(value) ?? value).join(" · ");
        const slot = Number.isInteger(member.slot) && member.slot >= 0 ? `Slot ${member.slot}` : "";
        const row = element("li");
        const bbl = member.bbl;
        const sectors = bblStatus(bbl) === "unknown" ? "Settori da verificare"
          : bbl === undefined ? "" : "Settori da 512 B segnalati " + bblCount(bbl.sectors) +
            " · In attesa " + bblCount(bbl.pending);
        const flags = Number.isInteger(bbl?.flags) ? bbl.flags &
          ~((reported.includes("write_error") ? 1 : 0) | (reported.includes("want_replacement") ? 2 : 0)) : 0;
        row.append(element("strong", deviceLabel(member.device)), element("span", [slot, description, sectors, flags && bblFlags(flags)].filter(Boolean).join(" · ")));
        members.append(row);
      }
      content.append(members);
    }
    if (array.members_truncated) content.append(element("p", "Elenco dei membri parziale.", "field-hint"));
    if (!activeJob && array.rejoin === true && arrayIdentity.test(array.uuid ?? "") &&
        Number.isInteger(array.member_count) && array.member_count > 1) {
      const action = element("button", "Verifica reintegro", "button");
      action.type = "button";
      action.dataset.rejoinArray = array.uuid;
      action.setAttribute("aria-label", `Verifica reintegro del membro originale di ${device}`);
      action.addEventListener("click", () => {
        if (state && !busy) request("plan", {revision: state.revision, mode: rejoinMode, disks: [], array_uuid: array.uuid});
      });
      const toolbar = element("div", undefined, "settings-toolbar");
      toolbar.append(action);
      content.append(element("p", "Il reintegro riaggiunge il membro originale e può avviare la ricostruzione dopo la conferma.", "field-hint"), toolbar);
    }
    item.append(summary, content);
    return item;
  }

  function partitionDetails(disk) {
    const panel = element("details");
    const parts = disk.partitions;
    panel.append(element("summary", parts.length ? `Partizioni rilevate (${parts.length})` : "Nessuna partizione rilevata"));
    if (!disk.partitions_complete) panel.append(element("p", "Elenco partizioni incompleto.", "field-hint"));
    if (!parts.length) {
      panel.append(element("p", "L'ispezione delle firme verifica la presenza di filesystem o volumi sul disco.", "field-hint"));
      return panel;
    }
    const allocated = parts.reduce((total, part) => total + part.size_bytes, 0);
    if (disk.partitions_complete && Number.isFinite(allocated) && allocated >= 0 && allocated <= disk.size_bytes) {
      panel.append(details([
        ["Capacità partizioni riportate", capacity(allocated)],
        ["Capacità fuori dalle partizioni riportate", capacity(disk.size_bytes - allocated)],
      ]));
    }
    for (const part of parts) {
      panel.append(details([
        ["Partizione", String(part.number)], ["Offset di inizio", capacity(part.start_bytes)],
        ["Capacità", capacity(part.size_bytes)],
        ["Allineamento al settore fisico", disk.physical_sector_bytes > 0 && Number.isFinite(part.start_bytes)
          ? (part.start_bytes % disk.physical_sector_bytes === 0 ? "Allineata" : "Disallineata") : "n.d."],
      ]));
    }
    return panel;
  }

  function renderDisk(disk, open) {
    const card = element("article", undefined, "layout-disk");
    const title = element("div", undefined, "view-toolbar");
    const inspect = element("button", undefined, "button layout-icon-button");
    inspect.append(inventoryIcon("inspect"), element("span", "Esamina disco"));
    inspect.type = "button";
    inspect.dataset.inspectDisk = disk.id;
    inspect.setAttribute("aria-label", `Esamina disco ${disk.device}`);
    inspect.addEventListener("click", () => inspectStorageDisk(disk.id));
    const name = element("h4", undefined, "layout-inventory-name");
    name.append(inventoryIcon("disk"), element("span", `${disk.device} · ${disk.model || "Modello n.d."}`));
    title.append(name, inspect);
    const summary = element("div", undefined, "layout-disk-summary");
    const port = [1,2,3,4].includes(disk.sata_port) ? "SATA " + disk.sata_port : disk.port;
    summary.append(element("span", [capacity(disk.size_bytes), port].filter(Boolean).join(" · ")),
      element("span", disk.protection ? protectedReason(disk.protection) : "Firme da verificare",
        disk.protection ? "layout-protected" : "field-hint"));
    const partitions = partitionDetails(disk);
    partitions.dataset.disk = disk.id;
    partitions.open = open.has(disk.id);
    partitions.append(details([["Settore logico", capacity(disk.logical_sector_bytes)],
      ["Settore fisico", capacity(disk.physical_sector_bytes)]]));
    card.append(title, summary, partitions);
    return card;
  }

  function replacementPartitions(recovery) {
    const partitions = [];
    for (const candidate of Array.isArray(recovery.candidates) ? recovery.candidates : []) {
      const disk = candidate && diskById(candidate.disk);
      if (!disk || !Array.isArray(candidate.partitions)) continue;
      for (const part of candidate.partitions) {
        if (Number.isInteger(part?.number) && part.number > 0 && Number.isFinite(part.size_bytes) && part.size_bytes > 0)
          partitions.push({disk, number: part.number, size: part.size_bytes, blank: candidate.blank === true});
      }
    }
    return partitions;
  }

  function renderRecovery(recovery, activeJob, selected) {
    const card = element("article", undefined, "layout-recovery-action");
    card.dataset.recoveryArray = recovery.array_uuid;
    const name = recovery.name || recovery.array_uuid;
    const heading = element("h3", undefined, "layout-inventory-name");
    heading.append(inventoryIcon("array"), element("span", name));
    card.append(heading, element("p", `${recovery.level.toUpperCase()} · ${recovery.array_uuid}`, "field-hint"));
    if (recovery.replacement_pending === true)
      card.append(element("p", "Sostituzione registrata. Segui lo stato del RAID per verificarne il completamento.", "field-hint"));
    if (activeJob) return card;

    function action(mode, label, type) {
      const button = element("button", label, "button");
      button.type = type;
      button.dataset.recoveryAction = mode;
      button.dataset.recoveryArray = recovery.array_uuid;
      button.setAttribute("aria-label", `${label} per ${name}`);
      return button;
    }
    const checks = [
      [recovery.assemble, assembleMode, "Verifica assemblaggio",
        "Dopo la conferma, il RAID degradato viene assemblato in sola lettura. Il filesystem resta smontato."],
      [recovery.reconcile, reconcileMode, "Verifica sostituzione",
        "Controlla la sostituzione registrata. Dopo la conferma, l’operazione può riprendere la ricostruzione RAID."],
    ];
    for (const [available, mode, label, explanation] of checks) {
      if (available !== true) continue;
      const verify = action(mode, label, "button");
      verify.addEventListener("click", () => {
        if (state && !busy) request("plan", {revision: state.revision, mode, disks: [], array_uuid: recovery.array_uuid});
      });
      const step = element("div", undefined, "layout-recovery-step");
      step.append(element("p", explanation, "field-hint"), verify);
      card.append(step);
    }
    if (recovery.replace === true) {
      const targets = replacementPartitions(recovery);
      if (!targets.length) {
        card.append(element("p", "Nessuna partizione di ricambio idonea.", "field-hint"));
        return card;
      }
      const form = element("form", undefined, "form-grid");
      const label = element("label", "Destinazione di ricambio");
      const select = element("select");
      const hint = element("p", undefined, "field-hint");
      hint.id = `layout-replacement-destination-${recovery.array_uuid}`;
      select.required = true;
      select.setAttribute("aria-describedby", hint.id);
      select.add(new Option("Seleziona destinazione", ""));
      const byTarget = new Map();
      for (const {disk, number, size, blank} of targets) {
        const device = [disk.device, disk.model, disk.port].filter(Boolean).join(" · ");
        const destination = blank ? `Disco senza partizioni · Partizione ${number} da creare` : `Partizione ${number}`;
        const key = `${disk.id}:${number}:${blank}`;
        select.add(new Option(`${device} · ${destination} · ${capacity(size)}`, key));
        byTarget.set(key, {disk, number, blank});
      }
      if (byTarget.has(selected)) select.value = selected;
      const verify = action(replaceMode, "Verifica nuovo membro", "submit");
      label.append(select);
      const toolbar = element("div", undefined, "settings-toolbar");
      toolbar.append(verify);
      form.append(label, hint, toolbar);
      function updateReplacementAction() {
        const target = byTarget.get(select.value);
        const blank = target?.blank;
        const text = blank ? "Verifica preparazione ricambio" : "Verifica nuovo membro";
        verify.dataset.recoveryAction = blank ? prepareMode : replaceMode;
        verify.textContent = text;
        verify.setAttribute("aria-label", `${text} per ${name}`);
        hint.textContent = blank ? "Dopo la conferma, Revival scrive la tabella GPT e crea la partizione sul disco scelto. Poi verifica il nuovo membro." :
          target ? "Dopo la conferma, Linux MD scrive sul ricambio per ricostruire il membro del RAID." :
            "Scegli una partizione libera o un disco da preparare prima di verificare il piano.";
      }
      updateReplacementAction();
      select.addEventListener("change", () => {
        dropPlan();
        updateReplacementAction();
        updateControls();
      });
      form.addEventListener("submit", event => {
        event.preventDefault();
        const target = byTarget.get(select.value);
        if (state && !busy && target) request("plan", {revision: state.revision, mode: target.blank ? prepareMode : replaceMode,
          disks: [target.disk.id], partition: target.number, array_uuid: recovery.array_uuid});
      });
      card.append(form);
    }
    return card;
  }

  const availableProfiles = choice => Array.isArray(choice?.format_profiles) ?
    choice.format_profiles.filter(profile => formatLabels.has(profile)) : [];
  const memberIdsComplete = ids => Array.isArray(ids) && ids.length >= 2 && new Set(ids).size === ids.length &&
    ids.every(id => typeof id === "string" && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(id));

  function formatChoices(profiles) {
    return profiles.map(profile => {
      const option = element("option", formatLabels.get(profile));
      option.value = profile;
      return option;
    });
  }

  function showVolumeFormat(volume, operation) {
    dropPlan();
    updateControls();
    volumeFormatForm.dataset.volume = volume.id;
    volumeFormatForm.dataset.mode = operation.mode;
    volumeFormatHeading.textContent = operation.mode === "format-volume" ? "Formatta il volume" : "Ricrea il RAID";
    volumeFormatTarget.textContent = `${volume.name || volume.id} · ${volume.mountpoint}`;
    volumeFormatProfile.replaceChildren(...formatChoices(availableProfiles(operation)));
    volumeFormatMedia.hidden = operation.check_media !== true;
    volumeFormatCheck.checked = false;
    volumeFormatDialog.showModal();
  }

  function renderVolume(volume) {
    const row = element("article", undefined, "layout-volume");
    row.dataset.volumeId = volume.id;
    const title = element("h3", undefined, "layout-inventory-name");
    title.append(inventoryIcon("array"), element("span", volume.name || volume.id));
    const fields = element("div", undefined, "layout-array-status");
    const level = typeof volume.level === "string" && volume.level ? volume.level.toUpperCase() : "";
    if (level) fields.append(element("span", level));
    const mounted = volume.mounted === true ? "Montato" : volume.mounted === false ? "Smontato" : "Stato da verificare";
    fields.append(element("span", mounted));
    if (volume.pending) fields.append(element("strong", "Intervento incompleto", "layout-protected"));
    const summary = element("div", undefined, "layout-volume-summary");
    summary.append(title, fields);
    if (volume.mountpoint) summary.append(element("p", volume.mountpoint, "field-hint"));
    row.append(summary);
    const manageable = typeof volume.mounted === "boolean" && !volume.pending && Array.isArray(volume.choices);
    const operations = manageable ? volume.choices.filter(choice => choice.available === true &&
      volumeActions.has(choice.mode) && (volumeMounts.has(choice.mode) || availableProfiles(choice).length) &&
      (choice.mode !== "recreate-volume" || memberIdsComplete(volume.devices))) : [];
    const toolbar = element("div", undefined, "settings-toolbar");
    for (const operation of operations) {
      const action = element("button", volumeActions.get(operation.mode), "button");
      action.type = "button";
      action.dataset.volume = volume.id;
      action.dataset.mode = operation.mode;
      action.setAttribute("aria-label", `${action.textContent} ${volume.name || volume.id}`);
      if (!volumeMounts.has(operation.mode)) action.setAttribute("aria-haspopup", "dialog");
      action.addEventListener("click", () => {
        if (!state || busy) return;
        if (!volumeMounts.has(operation.mode)) showVolumeFormat(volume, operation);
        else request("plan", {revision: state.revision, mode: operation.mode, disks: [], volume: volume.id});
      });
      toolbar.append(action);
    }
    if (toolbar.childElementCount) row.append(toolbar);
    return row;
  }

  function dropPlan() {
    clearTimeout(expiryTimer);
    if (candidate) {
      planDetails.replaceChildren();
      confirmationLabel.textContent = "Codice di conferma";
    }
    candidate = null;
    preview.hidden = true;
    phrase.value = "";
  }

  function updateControls() {
    const choice = selectedMode();
    const selected = selectedDisks().map(diskById);
    const count = selected.length;
    const enough = choice?.available && count === choice.disks;
    const matching = choice?.raid?.matching;
    section.setAttribute("aria-busy", String(busy));
    reload.disabled = busy;
    mountAction.disabled = busy || !state;
    choices.disabled = busy;
    volumeName.disabled = busy || volumeNameField.hidden;
    selection.disabled = busy;
    for (const input of selection.querySelectorAll("input")) {
      const compatibleGroup = !choice?.candidate_groups || !count || choice.candidate_groups.some(group =>
        group.includes(input.value) && selected.every(disk => group.includes(disk.id)));
      input.disabled = !input.checked && choice?.disks > 1 && (count >= choice.disks || !compatibleGroup ||
        (matching && count > 0 && diskById(input.value)?.[matching] !== selected[0]?.[matching]));
    }
    partitions.disabled = busy;
    formatOptions.disabled = busy;
    for (const button of inventory.querySelectorAll("button")) button.disabled = busy || !state;
    for (const button of volumes.querySelectorAll("button")) button.disabled = busy || !state;
    for (const button of arrays.querySelectorAll("button")) button.disabled = busy || !state;
    for (const button of recoveries.querySelectorAll("button")) {
      const picker = button.form?.querySelector("select");
      if (picker) picker.disabled = !state || (busy && document.activeElement !== picker);
      button.disabled = busy || !state || (picker && !picker.value);
    }
    next.disabled = busy || !state || !enough || (!partitionField.hidden && !partitions.value) ||
      (!formatOptions.hidden && !formatProfile.value) ||
      (!volumeNameField.hidden && !/^[A-Za-z0-9_-]{1,24}$/.test(volumeName.value));
    phrase.disabled = busy;
    selectionSummary.hidden = selection.hidden || !choice;
    if (!selectionSummary.hidden) {
      const current = `${count} di ${choice.disks} ${choice.disks === 1 ? "disco selezionato" : "dischi selezionati"}`;
      const partition = selected[0]?.format_partitions?.find(([number]) => String(number) === partitions.value);
      const factor = volumeProfiles.has(choice.mode) ? choice.raid?.data_disks : 1;
      const bytes = choice.target === "partition" ? partition?.[1] :
        (enough ? factor * Math.min(...selected.map(disk => disk?.layout_bytes ?? disk?.partitions.find(part => part.number === 3)?.size_bytes)) : undefined);
      selectionSummary.textContent = Number.isFinite(bytes)
        ? `${current} · Capacità indicativa ${capacity(bytes)}` : current;
    }
    commitButton.disabled = busy || !candidate || performance.now() >= expires ||
      (!confirmationField.hidden && phrase.value !== candidate.confirmation);
  }

  function renderPartitions() {
    const disk = diskById(selectedDisks()[0]);
    const needsPartition = selectedMode()?.target === "partition" && Boolean(disk);
    partitionField.hidden = !needsPartition;
    partitions.replaceChildren();
    if (needsPartition) {
      const placeholder = element("option", "Seleziona partizione");
      placeholder.value = "";
      partitions.append(placeholder);
      for (const [number, size] of disk.format_partitions ?? []) {
        const option = element("option", `Partizione ${number} · ${capacity(size)}`);
        option.value = String(number);
        partitions.append(option);
      }
      if (disk.format_partitions_truncated) {
        const remainder = element("option", "Elenco delle partizioni parziale");
        remainder.disabled = true;
        partitions.append(remainder);
      }
    }
    updateControls();
  }

  function renderSelection() {
    const choice = selectedMode();
    volumeNameField.hidden = !volumeProfiles.has(choice?.mode);
    volumeName.required = !volumeNameField.hidden;
    if (volumeNameField.hidden) volumeName.value = "";
    selection.hidden = !choice?.available || choice.disks === 0;
    selection.replaceChildren(element("legend", choice?.disks === 1 ? "Seleziona un disco" : "Dischi da utilizzare"));
    if (!selection.hidden) {
      const candidates = choice.candidates.map(diskById).filter(Boolean);
      const matching = choice.raid?.matching;
      const mixedSectors = matching === "logical_sector_bytes" && new Set(candidates.map(disk => disk[matching])).size > 1;
      for (const disk of candidates) {
        const label = element("label");
        const input = element("input");
        input.type = choice.disks === 1 ? "radio" : "checkbox";
        input.name = "disk";
        input.value = disk.id;
        const sector = mixedSectors ? ` · Settore logico ${capacity(disk[matching])}` : "";
        label.append(input, element("span", `${disk.device} · ${disk.model || "Modello n.d."} · ${capacity(disk.size_bytes)}${sector}`));
        selection.append(label);
      }
    }
    const profiles = availableProfiles(choice);
    formatOptions.hidden = profiles.length === 0;
    formatProfile.replaceChildren(...formatChoices(profiles));
    mediaField.hidden = formatOptions.hidden || choice?.check_media !== true;
    mediaCheck.checked = false;
    renderPartitions();
  }

  function renderJob(current) {
    if (JSON.stringify(job) === JSON.stringify(current)) return;
    job = current;
    const label = document.querySelector("#layout-job");
    const names = {
      queued: "In coda", partitioning: "Partizionamento", "raid-creating": "Creazione RAID",
      synchronizing: "Sincronizzazione iniziale", formatting: "Formattazione",
      unmounting: "Smontaggio del volume", mounting: "Montaggio del volume", validating: "Verifica del volume",
      assembling: "Assemblaggio degradato", rejoining: "Reintegro del membro originale",
      replacing: "Richiesta di sostituzione", reconciling: "Verifica sostituzione",
      "resetting-raid": "Ricreazione RAID1", adopting: "Salvataggio della configurazione",
      prepared: "Preparazione completata", partial: "Incompleta",
    };
    label.replaceChildren();
    if (!job) return;
    if (job.mode === "enable-bbl") Object.assign(names, window.revivalDashboard.bblPhases);
    const heading = (job.phase === "prepared" && recoveryActions.get(job.mode)?.[2]) || names[job.phase];
    label.append(element("h2", heading ?? "Stato da verificare"),
      element("p", `${actionName(job.mode)}${job.message ? " · " + job.message : ""}`));
    const reviewBBL = job.phase === "prepared" && Object.hasOwn(job, "bbl") && job.bbl !== "ready";
    if (reviewBBL) {
      const note = element("p", "Registro settori difettosi RAID1 · " + window.revivalDashboard.bblLabel(job.bbl), "settings-notice");
      if (["create-primary-raid1", "recreate-managed"].includes(job.mode)) {
        const link = element("a", "Apri SMART");
        link.href = "#storage/disks";
        note.append(" · ", link);
      }
      label.append(note);
    }
    if (!reviewBBL && job.phase === "prepared" && job.mode === "raid1-pair")
      label.append(element("p", "Il nuovo RAID1 è pronto per l’adozione. L’adozione verifica UUID, dischi e permessi prima di usare il volume.", "field-hint"));
    if (!reviewBBL && job.phase === "prepared" && job.mode === firstVolumeMode)
      label.append(element("p", "Seleziona Monta volume per verificare e attivare la scrittura. Configura gli utenti e le condivisioni dopo il montaggio.", "field-hint"));
    if (job.phase === "partial") {
      if (Object.hasOwn(names,job.failed_stage))
        label.append(element("p","Interruzione durante la fase “" + names[job.failed_stage] + "”."));
      const advice = job.mode === "enable-bbl" ? "Controlla RAID e servizi. Se disponibile, conserva il backup dei metadati da SMART e chiedi assistenza." :
        job.mode === "unmount-managed" ? "Chiudi eventuali file e sessioni sul volume, poi rileggi l’inventario." :
        job.mode === "mount-managed" ? "Controlla lo stato del volume e dei servizi. Il log riporta l’errore." :
        recoveryActions.has(job.mode) ? "Rileggi l’inventario e verifica lo stato del RAID prima di riprovare." :
        "Ispeziona le firme dei dischi coinvolti prima di preparare un altro piano.";
      label.append(element("p", advice, "settings-notice"));
    }
    for (const [key, name] of [["array_uuid", "UUID array"], ["filesystem_uuid", "UUID filesystem"]]) {
      if (job[key]) label.append(element("p", `${name} · ${job[key]}`, "field-hint"));
    }
  }

  function discardInventory() {
    unavailable.hidden = true;
    document.querySelector("#layout-compatibility")?.remove();
    state = null;
    window.revivalDashboard.forgetBayInventory?.();
  }

  function clearInventory() {
    discardInventory();
    renderedInventory = renderedRecoveries = renderedArrays = undefined;
    options.hidden = true;
    existing.hidden = true;
    volumeAccessLinks.hidden = true;
    mountAction.dataset.mode = "";
    raidInventory.hidden = true;
    registered.hidden = true;
    recoverySection.hidden = true;
    inspection.hidden = true;
    inventory.replaceChildren();
    arrays.replaceChildren();
    volumes.replaceChildren();
    bootRecovery.replaceChildren();
    mdRecovery.replaceChildren();
    recoveries.replaceChildren();
    inspection.replaceChildren();
    choices.replaceChildren();
    selection.replaceChildren();
    partitions.replaceChildren();
    volumeName.value = "";
    if (volumeFormatDialog.open) volumeFormatDialog.close();
    if (replacementHelp.open) replacementHelp.close();
    renderJob(null);
  }

  function renderOperation(choice, labelText, description) {
    const label = element("label");
    const input = element("input");
    input.type = "radio";
    input.name = "mode";
    input.value = choice.mode;
    const copy = element("span", undefined, "layout-choice-copy");
    copy.append(element("strong", labelText), element("small", description, "field-hint"));
    label.append(input, copy);
    return label;
  }

  function renderRecoveryStatus(data, activeJob) {
    const records = Array.isArray(data.recoveries) ? data.recoveries.filter(row => row &&
      arrayIdentity.test(row.array_uuid ?? "") && typeof row.level === "string" &&
      (row.assemble === true || row.replace === true || row.reconcile === true || row.replacement_pending === true)) : [];
    const {bootRecoveryRows, mdRecoveryRows, renderRaidRecovery} = window.revivalDashboard;
    const boot = bootRecoveryRows(data.boot_recovery);
    const md = mdRecoveryRows(data.arrays, boot);
    const canRejoin = !activeJob && Array.isArray(data.arrays) && data.arrays.some(array =>
      array.rejoin === true && arrayIdentity.test(array.uuid ?? "") && Number.isInteger(array.member_count) && array.member_count > 1);
    const showHelp = !activeJob && records.some(row => row.replace === true);
    recoverySection.hidden = !records.length && !boot.length && !md.length && !canRejoin;
    recoveryRejoin.hidden = !canRejoin;
    replacementTrigger.hidden = !showHelp;
    if (!showHelp && replacementHelp.open) replacementHelp.close();
    renderRaidRecovery(bootRecovery, boot);
    renderRaidRecovery(mdRecovery, md);

    const revision = JSON.stringify([activeJob, records, records.map(replacementPartitions)]);
    if (renderedRecoveries === revision) return;
    renderedRecoveries = revision;
    const focused = document.activeElement;
    const pane = focused?.closest(".layout-recovery-action");
    const focusArray = pane && pane.dataset.recoveryArray;
    const focusAction = pane && focused.dataset.recoveryAction;
    const selected = new Map(Array.from(recoveries.querySelectorAll("select"), input =>
      [input.closest(".layout-recovery-action").dataset.recoveryArray, input.value]));
    recoveries.replaceChildren(...records.map(row => renderRecovery(row, activeJob, selected.get(row.array_uuid))));
    if (!focusArray) return;
    const nextPane = Array.from(recoveries.children).find(row => row.dataset.recoveryArray === focusArray);
    const button = nextPane && Array.from(nextPane.querySelectorAll("button")).find(item =>
      item.dataset.recoveryAction === focusAction && (item.type !== "submit" || item.form.querySelector("select").value));
    const target = button || nextPane?.querySelector("select") || document.querySelector(recoverySection.hidden ? "#layout-heading" : "#layout-recovery-heading");
    target.focus({preventScroll: true});
  }

  function renderRaidInventory(data, activeJob) {
    raidInventory.hidden = (activeJob && !recoveryActions.has(data.job?.mode)) || !Array.isArray(data.arrays);
    const records = raidInventory.hidden ? [] : data.arrays.map(({sync_progress, ...array}) => array);
    const revision = JSON.stringify([raidInventory.hidden, records, data.arrays_truncated, activeJob]);
    if (renderedArrays === revision) return;
    renderedArrays = revision;

    const focused = document.activeElement;
    const focusArray = focused?.closest(".layout-array")?.dataset.array;
    const openArrays = new Set(Array.from(arrays.querySelectorAll("details[open]"), item => item.dataset.array));
    arrays.replaceChildren();
    if (!raidInventory.hidden) {
      if (records.length) arrays.append(...records.map(array => renderArray(array, openArrays, activeJob)));
      else arrays.append(element("p", "Nessun volume RAID rilevato.", "field-hint"));
      if (data.arrays_truncated) arrays.append(element("p", "Elenco dei volumi RAID parziale.", "field-hint"));
    }
    if (!focusArray) return;
    const nextArray = Array.from(arrays.children).find(row => row.dataset.array === focusArray);
    (nextArray?.querySelector(focused.dataset.rejoinArray ? "button" : "summary") || nextArray?.querySelector("summary") ||
      document.querySelector("#layout-heading")).focus({preventScroll: true});
  }

  function renderStatus(data, background) {
    if (data?.schema !== 1 || !/^[a-f0-9]{64}$/.test(data.revision) || !Array.isArray(data.disks) ||
        !Array.isArray(data.choices)) throw new Error("Inventario dischi non valido.");
    data.choices = data.choices.map(choice => {
      if (!volumeProfiles.has(choice.mode) || choice.candidate_set !== String(choice.disks)) return choice;
      return {...choice, candidates: data.candidate_sets?.[choice.candidate_set]};
    });
    state = data;
    if (!background) inspection.hidden = true;
    const activeJob = runningJob(data.job);
    window.revivalDashboard.rememberRecoveryInventory(data);
    renderRecoveryStatus(data, activeJob);
    renderRaidInventory(data, activeJob);
    renderJob(data.job);
    const {revision, boot_recovery, recoveries: recoveryRecords, arrays: raidRecords, arrays_truncated, job: observed, ...inventoryState} = data;
    const inventoryRevision = JSON.stringify([activeJob, inventoryState]);
    if (background && renderedInventory === inventoryRevision) return;
    renderedInventory = inventoryRevision;
    const internal = data.disks.filter(disk => disk.internal === true);
    const other = data.disks.filter(disk => disk.internal !== true);
    const blockers = new Set(data.choices.map(choice => choice.reason).filter(Boolean));
    const executable = new Map(data.choices.filter(choice => choice.available === true && (modeLabels.has(choice.mode) || volumeProfiles.has(choice.mode)) &&
      Array.isArray(choice.candidates) && choice.candidates.length >= choice.disks).map(choice => [choice.mode, choice]));
    const blocked = data.choices.filter(choice => choice.available === false &&
      (modeLabels.has(choice.mode) || volumeProfiles.has(choice.mode)));
    unavailable.hidden = !blocked.length || activeJob;
    if (!unavailable.hidden) {
      const reasons = element("dl");
      for (const choice of blocked) {
        const pair = element("div");
        pair.append(element("dt", actionName(choice.mode)), element("dd", protectedReason(choice.reason)));
        reasons.append(pair);
      }
      unavailable.replaceChildren(element("summary", "Operazioni non disponibili · " + blocked.length), reasons);
    }
    const newVolumes = [...volumeProfiles].filter(([mode]) => executable.has(mode));
    const existingPolicy = blockers.has("existing_data_policy");
    const managed = data.managed;
    const mountChoices = data.choices.filter(choice => mountLabels.has(choice.mode));
    const availableMount = mountChoices.find(choice => choice.available === true);
    const mountedState = {mounted: "Montato", unmounted: "Smontato", unavailable: "Stato da verificare"};
    existing.hidden = activeJob || (!managed && (executable.size > 0 || (!existingPolicy && !blockers.has("active_md_or_swap"))));
    volumeAccessLinks.hidden = existing.hidden || managed?.access !== "read-write";
    mountAction.hidden = !availableMount;
    mountAction.dataset.mode = availableMount?.mode ?? "";
    mountAction.textContent = availableMount ? actionName(availableMount.mode) : "";
    existingNote.textContent = existingPolicy
      ? "Revival protegge il volume dati corrente. Per formattare il filesystem del RAID o sostituire l’array occorre un percorso di manutenzione con servizi fermi e volume smontato."
      : "L’inventario segnala un RAID attivo o uno spazio di swap in uso. Per preparare nuovi dischi serve una finestra di manutenzione.";
    if (managed) {
      const applicable = mountChoices.find(choice => choice.mode === (managed.state === "mounted" ? "unmount-managed" : "mount-managed"));
      const blockedEdit = managed.state === "unmounted" && !executable.has("format-managed") &&
        data.choices.find(choice => choice.mode === "format-managed")?.reason;
      const reason = (!availableMount && applicable?.reason) || blockedEdit;
      const note = managed.state === "mounted" && availableMount ? "Smonta il volume per formattarlo o ricreare il RAID." :
        (reason ? protectedReason(reason) : "");
      const stateLabel = managed.access === "read-write" ? "Montato in lettura e scrittura" :
        managed.access === "read-only" ? "Montato in sola lettura" : mountedState[managed.state] ?? mountedState.unavailable;
      existingNote.textContent = [stateLabel, note].filter(Boolean).join(" · ");
    }
    options.hidden = data.controller !== "ready" || !internal.length || activeJob ||
      (!newVolumes.length && (managed ? executable.size === 0 : !existing.hidden));
    document.querySelector("#layout-options-heading").textContent = executable.has(firstVolumeMode) ? "Primo volume dati" :
      newVolumes.length ? "Operazioni disponibili" : managed ? "Interventi sul volume" : "Nuova configurazione";
    form.hidden = executable.size === 0;
    const blocker = [...blockers].find(reason => reason !== "insufficient_candidates") ?? blockers.values().next().value;
    const oldStatus = data.choices.some(choice => choice.available === true && !Array.isArray(choice.candidates));
    admission.textContent = executable.has(firstVolumeMode)
      ? "Per iniziare da due dischi nuovi, scegli il volume dati principale e verifica le firme nel piano."
      : "Verifica il piano per controllare le firme sui dischi selezionati.";
    if (form.hidden)
      admission.textContent = oldStatus ? "Rileggi l’inventario con una versione aggiornata di Revival." : protectedReason(blocker);
    const controller = {
      ready: internal.length ? `Dischi SATA interni rilevati · ${internal.length}` : "Nessun disco SATA interno rilevato.",
      unavailable: "Controller o inventario non disponibile.",
      initializing: "Controller in inizializzazione. Rileggi l'inventario tra poco.",
    };
    document.querySelector("#layout-controller").textContent = controller[data.controller] ?? controller.unavailable;
    const volumeRecords = Array.isArray(data.volumes) ? data.volumes : [];
    registered.hidden = activeJob || (data.volumes_unavailable !== true && volumeRecords.length === 0);
    if (!registered.hidden && data.volumes_unavailable === true)
      volumes.replaceChildren(element("p", "Registro dei volumi non leggibile. Rileggi l’inventario.", "field-hint"));
    else volumes.replaceChildren(...(registered.hidden ? [] : volumeRecords.map(renderVolume)));
    const openDisks = new Set(Array.from(inventory.querySelectorAll("details[open]"), item => item.dataset.disk));
    inventory.replaceChildren(...internal.map(disk => renderDisk(disk, openDisks)));
    if (other.length) inventory.append(element("h4", "Altri dispositivi rilevati", "layout-other"),
      ...other.map(disk => renderDisk(disk, openDisks)));
    choices.replaceChildren(element("legend", "Operazione"));
    if (executable.has(firstVolumeMode)) {
      const group = element("div", undefined, "layout-operation-group");
      group.append(renderOperation(executable.get(firstVolumeMode), ...modeLabels.get(firstVolumeMode)));
      choices.append(group);
    }
    if (newVolumes.length) {
      const profiles = element("div", undefined, "layout-operation-group");
      profiles.append(element("h3", "Crea un volume"));
      for (const [mode, [label, description]] of newVolumes)
        profiles.append(renderOperation(executable.get(mode), label, description));
      choices.append(profiles);
    }
    const otherOperations = element("div", undefined, "layout-operation-group");
    for (const [mode, [labelText, description]] of modeLabels) {
      const choice = executable.get(mode);
      if (!choice || mode === firstVolumeMode) continue;
      const tradeoff = choice.raid?.level === "raid1" && choice.raid.tolerated_failures === 1
        ? "Tollera il guasto di un disco. La capacità è limitata al disco più piccolo." : description;
      const copyText = mode === "recreate-managed" && choice.candidate_groups?.length > 1 ?
        "Usa i due membri attuali oppure scegli due dischi SATA liberi per il nuovo volume." : tradeoff;
      otherOperations.append(renderOperation(choice, labelText, copyText));
    }
    if (otherOperations.childElementCount) {
      if (newVolumes.length) otherOperations.prepend(element("h3", managed ? "Volume dati principale" : "Preparazione dei dischi"));
      choices.append(otherOperations);
    }
    renderSelection();
  }

  function renderInspection(data) {
    if (!data?.disk || !Array.isArray(data.signatures)) throw new Error("Esito ispezione non valido.");
    inspection.replaceChildren(element("h3", `Firme rilevate · ${data.disk.device}`));
    inspection.append(partitionDetails(data.disk));
    if (data.signatures_complete === false)
      inspection.append(element("p", "Ispezione limitata. L'elenco delle firme è incompleto.", "field-hint"));
    if (!data.signatures.length) inspection.append(element("p", data.signatures_complete === false
      ? "Nessuna firma nei risultati disponibili." : "L'ispezione non ha rilevato firme."));
    else {
      const lines = element("ul");
      for (const item of data.signatures) {
        const location = item.partition === null ? "Disco" : `Partizione ${item.partition}`;
        lines.append(element("li", [location, item.type, item.kind, item.uuid].filter(Boolean).join(" · ")));
      }
      inspection.append(lines);
    }
    inspection.hidden = false;
  }

  function validRecoveryPlan(data, submitted) {
    if (data.array_uuid !== submitted.array_uuid || data.filesystem !== null ||
        data.partition_table !== (submitted.mode === prepareMode ? "gpt" : "unchanged")) return false;
    const memberAndSlot = () => typeof data.member === "string" && /^\/dev\/sd[a-z]{1,3}[1-9][0-9]*$/.test(data.member) &&
      Number.isInteger(data.slot) && data.slot >= 0;
    if (submitted.mode === rejoinMode) {
      const array = state.arrays?.find(row => row.uuid === submitted.array_uuid);
      return array?.rejoin === true && (data.volume ?? null) === array.rejoin_volume &&
        memberAndSlot() && data.slot < array.member_count;
    }
    const recovery = state.recoveries?.find(row => row.array_uuid === submitted.array_uuid);
    if (!recovery || (data.volume ?? null) !== recovery.volume) return false;
    if (submitted.mode === assembleMode) {
      return recovery.assemble === true && Number.isInteger(data.available_members) && Number.isInteger(data.expected_members) &&
        data.available_members > 0 && data.available_members < data.expected_members;
    }
    if (submitted.mode === reconcileMode) return recovery.reconcile === true;
    if (recovery.replace !== true) return false;
    const target = replacementPartitions(recovery).find(({disk, number}) => disk.id === submitted.disks[0] &&
      number === submitted.partition);
    if (!target || target.blank !== (submitted.mode === prepareMode)) return false;
    return submitted.mode === prepareMode || (memberAndSlot() && data.member === `${target.disk.device}${target.number}`);
  }

  function renderPlan(data, submitted) {
    const recoveryAction = recoveryActions.get(submitted.mode);
    const primaryMount = mountLabels.has(submitted.mode);
    const registeredAction = volumeActions.has(submitted.mode);
    const registeredMount = volumeMounts.has(submitted.mode);
    const registeredFormat = submitted.mode === "format-volume";
    const registeredRecreate = submitted.mode === "recreate-volume";
    const simpleMount = primaryMount || registeredMount;
    const managedFormat = submitted.mode === "format-managed";
    const managedRecreate = submitted.mode === "recreate-managed";
    const newProfile = volumeProfiles.has(submitted.mode) ? state.choices.find(choice => choice.mode === submitted.mode) : null;
    const firstVolume = submitted.mode === firstVolumeMode;
    const implicitMembers = primaryMount || managedFormat;
    const managed = state.managed;
    const volume = registeredAction ? state.volumes?.find(row => row.id === submitted.volume) : null;
    const expectedMembers = managed?.members?.length === 2 ? managed.members : [];
    const plannedMembers = Array.isArray(data?.layout) ? new Set(data.layout.map(item => item.disk)) : new Set();
    if (data?.schema !== 1 || !/^[a-f0-9]{32}$/.test(data.plan_id) || !/^[a-f0-9]{12}$/.test(data.confirmation) ||
        !Array.isArray(data.layout) || !Number.isInteger(data.expires_in) || data.expires_in <= 0 ||
        data.mode !== submitted.mode ||
        (firstVolume && (data.activation !== "mount-managed" || data.partition_table !== "gpt" || data.filesystem !== "ext4" ||
          data.layout.some(item => item.partition !== 3 || item.role !== "raid1-member"))) ||
        (recoveryAction && !validRecoveryPlan(data, submitted)) ||
        (newProfile && (data.raid_level !== newProfile.raid?.level || data.name !== submitted.name)) ||
        (registeredAction && (!volume || data.volume !== volume.id || data.mountpoint !== volume.mountpoint ||
          data.name !== volume.name || data.array_uuid !== volume.array_uuid || data.filesystem_uuid !== volume.filesystem_uuid)) ||
        (registeredRecreate && (!memberIdsComplete(volume.devices) || !memberIdsComplete(data.devices) ||
          data.devices.length !== volume.devices.length ||
          data.devices.some(id => !volume.devices.includes(id)))) ||
        ((implicitMembers || managedRecreate) && (data.array_uuid !== managed?.array_uuid || data.filesystem_uuid !== managed?.filesystem_uuid)) ||
        (implicitMembers ? (data.layout.length !== expectedMembers.length || expectedMembers.some(id => !plannedMembers.has(id) || !diskById(id))) :
          data.layout.length !== submitted.disks.length || data.layout.some((item, i) =>
            item.disk !== submitted.disks[i] || (submitted.partition && item.partition !== submitted.partition))) ||
        (submitted.format_profile && data.format_profile !== submitted.format_profile) ||
        Boolean(data.check_media) !== Boolean(submitted.check_media))
      throw new Error("Piano di preparazione non valido.");
    candidate = data;
    expires = performance.now() + data.expires_in * 1000;
    const container = planDetails;
    const contents = {
      [rejoinMode]: "Linux MD reintegra il membro originale e ricostruisce la ridondanza. La ricostruzione può riscrivere i dati sul membro reintegrato.",
      [assembleMode]: "Linux MD assembla il RAID degradato in sola lettura. Il volume rimane smontato.",
      [replaceMode]: "Linux MD ricostruisce la ridondanza sulla partizione di ricambio. Il filesystem del volume viene conservato.",
      [prepareMode]: "Revival crea la tabella GPT e la partizione di ricambio sul disco verificato privo di firme riconoscibili. Potrai confermare la sostituzione in un secondo passaggio.",
      [reconcileMode]: "Revival verifica la sostituzione registrata rispetto allo stato di Linux MD e aggiorna il registro in base all’esito.",
      "unmount-managed": "Revival ferma i servizi che usano questo volume e lo smonta. Il volume rimane smontato fino a un tuo comando.",
      "mount-managed": "Revival rimonta il volume e riprende i servizi attivi prima dello smontaggio.",
      "mount-volume": "Revival monta soltanto il volume selezionato.",
      "unmount-volume": "Revival smonta soltanto il volume selezionato.",
      "format-volume": "Revival ricrea ext4 sul volume selezionato. Tutti i suoi file verranno cancellati.",
      "recreate-volume": "Revival ricrea il RAID sulle partizioni elencate. Tutti i file del volume verranno cancellati.",
      "format-managed": "Revival ricrea ext4 sul volume. Tutti i file verranno cancellati. Il RAID conserva i suoi membri.",
      "recreate-managed": data.replacement_members ?
        "Revival prepara il nuovo volume sui due dischi scelti e conserva intatti i due membri precedenti." :
        "Revival ricrea il RAID1 sui membri attuali. I file del volume verranno cancellati.",
      [firstVolumeMode]: "Revival prepara un RAID1 sui due dischi selezionati e li registra come volume dati principale. I dati dei dischi verranno cancellati. Il montaggio sarà un passaggio separato.",
      "format-partition": "La formattazione sovrascrive i dati presenti nella partizione scelta. La tabella GPT viene conservata.",
    };
    container.replaceChildren(element("p", contents[data.mode] ??
      "La nuova tabella GPT sovrascrive la struttura attuale dei dischi scelti e può rendere inaccessibili i dati presenti."));
    if (volume) container.append(details([["Volume", volume.name || volume.id], ["Punto di montaggio", volume.mountpoint],
      ["UUID RAID attuale", volume.array_uuid]]));
    if (registeredRecreate) {
      const members = element("ul");
      members.setAttribute("aria-label", "Partizioni del RAID");
      for (const id of data.devices) members.append(element("li", `PARTUUID ${id}`));
      container.append(members);
    }
    if (recoveryAction) {
      const array = state.arrays?.find(row => row.uuid === data.array_uuid);
      const recovery = state.recoveries?.find(row => row.array_uuid === data.array_uuid);
      const rows = [["UUID RAID", data.array_uuid]];
      if (recovery?.name || array) rows.unshift(["RAID esistente", recovery?.name || deviceLabel(array.device)]);
      if (data.mode === assembleMode)
        rows.push(["Membri disponibili", `${data.available_members} di ${data.expected_members}`], ["Modalità", "Sola lettura"]);
      else if (data.mode === prepareMode)
        rows.push(["Tabella", "GPT nuova"], ["Partizione da creare", String(submitted.partition)]);
      else if (data.mode !== reconcileMode)
        rows.push([data.mode === rejoinMode ? "Membro originale" : "Partizione sostitutiva", data.member],
          ["Posizione RAID", String(data.slot)], ["Filesystem", "Conservato"]);
      container.append(details(rows));
    } else if (!simpleMount) {
      const rows = [["Operazione", actionName(data.mode)], ["Tabella", data.partition_table === "gpt" ? "GPT nuova" : "Conservata"],
        ["Filesystem", data.filesystem ?? "Nessuno"]];
      if (newProfile) rows.push(["Nome del volume", data.name]);
      if (data.format_profile) rows.push(["Modalità", formatLabels.get(data.format_profile)]);
      if (data.check_media) rows.push(["Controllo", "Lettura di tutti i blocchi del volume RAID"]);
      if (!data.replacement_members) container.append(element("p", managedFormat || managedRecreate || registeredFormat || registeredRecreate ?
        "Se vuoi conservare i dati del volume, fai una copia prima di confermare." :
        "Se vuoi conservare i dati dei dischi selezionati, fai una copia prima di confermare.", "field-hint"));
      container.append(details(rows));
    }
    if (data.mode === "raid1-pair" || firstVolume) {
      const bytes = Math.min(...data.layout.map(item => item.size_bytes));
      container.append(element("p", `Capacità del RAID1 fino a ${capacity(bytes)} prima dei metadati. Il volume sarà smontato a fine preparazione.`, "field-hint"));
    }
    if (newProfile) {
      const bytes = data.capacity_bytes ?? newProfile.raid?.data_disks * Math.min(...data.layout.map(item => item.size_bytes));
      if (Number.isFinite(bytes))
        container.append(element("p", `Capacità indicativa ${capacity(bytes)} prima dei metadati.`, "field-hint"));
    }
    const list = element("ul");
    for (const item of data.layout) {
      const disk = state.disks.find(row => row.id === item.disk);
      const volume = item.partition == null ? "" : ` · Partizione ${item.partition}`;
      const role = item.role === "raid1-member" ? " · Membro RAID1" : item.role === "raid-member" ? " · Membro RAID" : "";
      const label = [disk?.device ?? item.disk, disk?.model, disk?.port].filter(Boolean).join(" · ") +
        `${volume}${Number.isFinite(item.size_bytes) ? ` · ${capacity(item.size_bytes)}` : ""}${Number.isFinite(item.start_bytes) ? ` · Da ${capacity(item.start_bytes)}` : ""}${role}`;
      list.append(element("li", label));
    }
    if (list.childElementCount) container.append(list);
    if (!simpleMount) confirmationLabel.textContent = `Per confermare entro ${data.expires_in} secondi digita ${data.confirmation}`;
    phrase.value = "";
    phrase.required = !simpleMount;
    confirmationField.hidden = simpleMount;
    commitButton.classList.toggle("danger", (!simpleMount && !recoveryAction) || data.mode === prepareMode);
    commitButton.classList.toggle("primary", simpleMount || Boolean(recoveryAction && data.mode !== prepareMode));
    commitButton.textContent = recoveryAction ? recoveryAction[1] : simpleMount ? actionName(data.mode) :
      managedFormat || registeredFormat ? "Conferma formattazione" :
      managedRecreate ? "Conferma ricreazione RAID1" : registeredRecreate ? "Conferma ricreazione RAID" : "Conferma preparazione";
    preview.hidden = false;
    expiryTimer = setTimeout(() => {
      dropPlan();
      message.textContent = "Il piano è scaduto. Verifica nuovamente prima di confermare.";
      updateControls();
      watchJob();
    }, data.expires_in * 1000);
  }

  async function request(action, body, background = false) {
    if (busy || !active || !window.revivalDashboard.canRead() || (background && (reading || candidate))) return;
    if (!background) reading?.abort();
    const startedOn = entry;
    const controller = action ? undefined : new AbortController();
    reading = controller;
    let refreshInventory = false;
    clearTimeout(jobTimer);
    if (!background) {
      document.querySelector("#layout-compatibility")?.remove();
      busy = true;
      dropPlan();
      message.classList.remove("settings-notice");
      message.textContent = "Attendi il risultato…";
      updateControls();
    }
    try {
      const data = await window.revivalDashboard.request("/api/storage-layout" + (action ? "?action=" + action : ""),
        body, controller?.signal);
      if (startedOn !== entry || controller?.signal.aborted) return;
      if (action === "inspect") renderInspection(data);
      else if (action === "plan") renderPlan(data, body);
      else if (action === "commit") {
        if (!data?.job) throw new Error("Esito preparazione non verificabile. Rileggi l'inventario.");
        const recovery = recoveryActions.has(data.job.mode);
        renderJob(data.job);
        discardInventory();
        options.hidden = true;
        existing.hidden = true;
        if (!recovery) raidInventory.hidden = true;
        registered.hidden = true;
        refreshInventory = recovery || !runningJob(data.job);
      } else if (background && data?.schema === 1 && runningJob(data.job) && !recoveryActions.has(data.job.mode)) renderJob(data.job);
      else renderStatus(data, background);
      message.classList.remove("settings-notice");
      message.textContent = action === "commit" && runningJob(job) ?
        (recoveryActions.has(job.mode) ? "Richiesta ricevuta. Segui lo stato del RAID." : "Preparazione avviata. Lo stato si aggiorna automaticamente.") : "";
      watchJob();
    } catch (error) {
      if (startedOn !== entry || controller?.signal.aborted) return;
      message.classList.add("settings-notice");
      if (background && (!error.status || error.status >= 500)) {
        message.textContent = "Stato aggiornato in ritardo. Nuova lettura in attesa.";
        watchJob(6000);
        return;
      }
      if (error.status === 401 || error.status === 403) {
        clearInventory();
        document.querySelector("#layout-controller").textContent = "Inventario non disponibile.";
      } else if (!action || action === "commit" || error.status === 409) {
        discardInventory();
        options.hidden = true;
        existing.hidden = true;
        raidInventory.hidden = true;
        registered.hidden = true;
        recoverySection.hidden = true;
        document.querySelector("#layout-controller").textContent = "Inventario da rileggere.";
      }
      message.textContent = action === "commit" && !error.status
        ? "Risposta alla preparazione assente. Rileggi l'inventario prima di intervenire."
        : protectionLabels.get(error.message) ?? error.message;
      const reason = error.layout?.reason;
      const sector = reason === "logical_sector_mismatch";
      if (sector || reason === "insufficient_capacity") {
        const {minimum_bytes, available_bytes, required_logical_bytes, candidate_logical_bytes} = error.layout;
        const pair = sector ? [required_logical_bytes,candidate_logical_bytes] : [minimum_bytes,available_bytes];
        if (pair.every(n => Number.isSafeInteger(n) && n > 0) && pair[0] !== pair[1]) {
          const comparison = element("dl", undefined, "volume-facts");
          comparison.id = "layout-compatibility";
          const labels = sector ? ["Settore richiesto","Settore del ricambio"] : ["Capacità minima","Capacità del ricambio"];
          pair.forEach((value,i) => {
            const item = element("div");
            item.append(element("dt", labels[i]),element("dd",value.toLocaleString("it-IT") + " byte"));
            comparison.append(item);
          });
          message.after(comparison);
        }
      }
    } finally {
      if (reading === controller) reading = undefined;
      if (!background) {
        busy = false;
        updateControls();
        if (active && window.revivalDashboard.canRead() &&
            (startedOn !== entry || refreshInventory || controller?.signal.aborted)) request();
      } else if (!controller?.signal.aborted) updateControls();
    }
    if (action === "plan" && candidate) document.querySelector("#layout-preview-heading").focus();
    if (active && state && !action && !background) queueMicrotask(() => window.revivalDashboard.focusLayout?.());
    if (action === "inspect" && !inspection.hidden) inspection.focus();
  }

  reload.addEventListener("click", () => request());
  mountAction.addEventListener("click", () => {
    const mode = mountAction.dataset.mode;
    if (state && mountLabels.has(mode)) request("plan", {revision: state.revision, mode, disks: []});
  });
  form.addEventListener("change", event => {
    dropPlan();
    if (event.target.name === "mode") renderSelection();
    else if (event.target.name === "disk") renderPartitions();
    else updateControls();
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    const choice = selectedMode();
    const disks = selectedDisks();
    if (!state || !choice?.available || disks.length !== choice.disks || next.disabled) return;
    const body = {revision: state.revision, mode: choice.mode, disks};
    if (!volumeNameField.hidden) body.name = volumeName.value;
    if (choice.target === "partition") body.partition = Number(partitions.value);
    if (!formatOptions.hidden) body.format_profile = formatProfile.value;
    if (!mediaField.hidden && mediaCheck.checked) body.check_media = true;
    request("plan", body);
  });
  volumeName.addEventListener("input", () => {
    dropPlan();
    updateControls();
  });
  document.querySelector("#layout-volume-format-cancel").addEventListener("click", () => volumeFormatDialog.close());
  volumeFormatDialog.addEventListener("close", () => {
    if (volumeFormatDialog.open) return;
    delete volumeFormatForm.dataset.volume;
    delete volumeFormatForm.dataset.mode;
    volumeFormatTarget.textContent = "";
    volumeFormatProfile.replaceChildren();
    volumeFormatCheck.checked = false;
  });
  volumeFormatForm.addEventListener("submit", event => {
    event.preventDefault();
    const {volume, mode} = volumeFormatForm.dataset;
    const format_profile = volumeFormatProfile.value;
    if (!state || busy || !volumeFormatDialog.open || !volumeActions.has(mode) || volumeMounts.has(mode) ||
        !formatLabels.has(format_profile)) return;
    const body = {revision: state.revision, mode, disks: [], volume, format_profile};
    if (!volumeFormatMedia.hidden && volumeFormatCheck.checked) body.check_media = true;
    volumeFormatDialog.close();
    request("plan", body);
  });
  phrase.addEventListener("input", updateControls);
  commit.addEventListener("submit", event => {
    event.preventDefault();
    if (!candidate || commitButton.disabled || performance.now() >= expires) return;
    request("commit", {plan_id: candidate.plan_id, confirmation: confirmationField.hidden ? candidate.confirmation : phrase.value});
  });
  document.querySelector("#layout-back").addEventListener("click", () => {
    const backToMount = mountLabels.has(candidate?.mode);
    const volumeButton = candidate?.volume && [...volumes.querySelectorAll("button[data-volume]")]
      .find(button => button.dataset.volume === candidate.volume && button.dataset.mode === candidate.mode);
    const rejoinButton = candidate?.mode === rejoinMode && [...arrays.querySelectorAll("button[data-rejoin-array]")]
      .find(button => button.dataset.rejoinArray === candidate.array_uuid);
    const recoveryButton = candidate && [...recoveries.querySelectorAll("button[data-recovery-action]")]
      .find(button => button.dataset.recoveryArray === candidate.array_uuid && button.dataset.recoveryAction === candidate.mode);
    dropPlan();
    updateControls();
    (rejoinButton || recoveryButton || volumeButton || (backToMount ? mountAction : next)).focus();
    watchJob();
  });
  document.addEventListener("revival-view", ({detail}) => {
    const visible = detail.view === "layout" && detail.administrator;
    if (!detail.administrator && (state || job)) clearInventory();
    if (active === visible) return;
    active = visible;
    entry++;
    clearTimeout(jobTimer);
    if (!active) reading?.abort();
    if (volumeFormatDialog.open) volumeFormatDialog.close();
    if (replacementHelp.open) replacementHelp.close();
    dropPlan();
    if (active) request();
  });
  document.addEventListener("visibilitychange", () => {
    if (!active) return;
    if (document.hidden) {
      entry++;
      clearTimeout(jobTimer);
      reading?.abort();
      if (volumeFormatDialog.open) volumeFormatDialog.close();
      if (replacementHelp.open) replacementHelp.close();
      dropPlan();
      updateControls();
    } else request();
  });
  document.addEventListener("revival-session-paused", () => {
    clearTimeout(jobTimer);
    reading?.abort();
  });
  document.addEventListener("revival-session-ready", () => request());
})();

// Dashboard module: torrents
(() => {
  const view = document.querySelector("#torrents");
  const find = id => view.querySelector("#torrents-" + id);
  const queue = find("queue");
  const state = find("state");
  const search = find("search");
  const details = find("detail");
  const inspector = find("inspector");
  const controls = [...view.querySelectorAll("[data-torrent-command]")];
  const commandTarget = find("toolbar-target");
  const removeDialog = find("remove-dialog");
  const filters = [...view.querySelectorAll("[data-torrent-filter]")];
  const tabs = [...view.querySelectorAll("[data-torrent-tab]")];
  const magnetForm = find("magnet-form");
  const fileForm = find("file-form");
  const addPanel = find("add-panel");
  const addAdvanced = find("add-advanced");
  const addSubmit = find("add-submit");
  const addDirectory = find("add-directory");
  const addPrevious = find("add-replace");
  const addSeparate = find("add-separate");
  const addCheck = find("add-check");
  const addCompletion = find("add-completion");
  const addContext = find("add-context");
  const addPreview = find("add-preview");
  const addFeedback = find("add-feedback");
  const sample = find("sample");
  const sampleTime = sample.querySelector("time");
  const dropzone = find("dropzone");
  const period = find("refresh-period");
  const base = "/api/torrents";
  const mib = 1024 * 1024;
  const numberFormat = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 1});
  const timeFormat = new Intl.DateTimeFormat("it-IT", {timeStyle: "medium"});
  const priorities = ["Disattivata", "Bassa", "Normale", "Alta"];
  const completionLabels = new Map([["inherit", "Impostazione del servizio"], ["standard", "Standard"],
    ["full", "Completa"], ["incremental", "Incrementale"]]);
  const completionFallbacks = new Map([
    ["baseline_missing", "Riferimento iniziale non disponibile"], ["io", "Errore di accesso ai dati"],
    ["mapping", "Corrispondenza tra file e pezzi non verificabile"], ["file_state", "Stato dei file non verificabile"],
    ["all_pieces", "Il controllo selettivo non ridurrebbe la rilettura"],
  ]);
  const history = [];
  const visited = [];
  const detailCounts = new Map();
  let entries = [];
  let offset = 0;
  let nextOffset = null;
  let selected = null;
  let tab = "general";
  let filter = "all";
  let sort = {key: "", direction: 1};
  let summary = {};
  let busy = false;
  let available = false;
  let pollTimer;
  let pollController;
  let pollReading;
  let activeView = false;
  let detailController;
  let networkController;
  let networkData;
  let pendingRemoval;
  const keepFilesText = find("remove-description").textContent;
  let inspectedTorrent;
  let magnetLookup;
  // Keep only the selected destination and verification option for this view.

  find("web-port").textContent = location.port || "443";
  try {
    const saved = localStorage.getItem("revival-torrent-refresh");
    if (Array.from(period.options).some(option => option.value === saved)) period.value = saved;
  } catch { /* Browser storage is optional. */ }

  function node(tag, text) {
    const result = document.createElement(tag);
    if (text !== undefined) result.textContent = text;
    return result;
  }

  function writeText(element, text) {
    if (element.textContent !== text) element.textContent = text;
  }

  function finite(value) {
    return Number.isFinite(value) && value >= 0;
  }

  function bytes(value) {
    if (!finite(value)) return "n.d.";
    const units = ["B", "KiB", "MiB", "GiB", "TiB"];
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
      value /= 1024;
      unit++;
    }
    return numberFormat.format(value) + " " + units[unit];
  }

  function payloadBytes(torrent) {
    const {size_bytes: logical, payload_bytes: payload, padding_bytes: padding} = torrent;
    if (!Number.isSafeInteger(logical) || !Number.isSafeInteger(payload) || payload < 0 || payload > logical ||
        (padding != null && (!Number.isSafeInteger(padding) || padding !== logical - payload))) return null;
    return payload;
  }

  function rate(value) {
    return finite(value) ? bytes(value) + "/s" : "n.d.";
  }

  function number(value) {
    return finite(value) ? numberFormat.format(value) : "n.d.";
  }

  function ratio(value) {
    return finite(value) ? number(value / 1000) : "n.d.";
  }

  function eta(seconds) {
    if (seconds < 60) return "< 1 min";
    if (seconds < 3600) return Math.ceil(seconds / 60) + " min";
    if (seconds < 86400) return Math.floor(seconds / 3600) + " h " + Math.floor(seconds % 3600 / 60) + " min";
    return number(seconds / 86400) + " g";
  }

  function hash(value) {
    return typeof value === "string" && /^[0-9a-f]{40}$/i.test(value);
  }

  function progress(torrent) {
    if (!finite(torrent.done_bytes) || !finite(torrent.size_bytes) || torrent.size_bytes === 0) return null;
    return Math.min(torrent.done_bytes / torrent.size_bytes, 1);
  }

  function verificationProgress(torrent) {
    if (incrementalCheck(torrent)) return null;
    if (!finite(torrent.checked_chunks) || !finite(torrent.total_chunks) || !torrent.total_chunks) return null;
    return Math.min(torrent.checked_chunks / torrent.total_chunks, 1);
  }

  function incrementalCheck(torrent) {
    return torrent.check_phase === "incremental" ||
      (torrent.check_phase === "final" && torrent.completion_mode === "incremental");
  }

  function protectedSession(torrent) {
    return hash(torrent?.protected_by) || hash(torrent?.superseded_by);
  }

  function category(torrent) {
    if (protectedSession(torrent)) return "paused";
    if (torrent.checking) return "checking";
    if (!torrent.active && !torrent.started) return "paused";
    return torrent.complete ? "seed" : "download";
  }

  function status(torrent) {
    if (hash(torrent.superseded_by)) return "Sostituita";
    if (hash(torrent.protected_by)) return "Sospesa per aggiornamento";
    if (torrent.metadata_only) {
      if (!torrent.metadata_pending) return "Metadati pronti";
      if (torrent.checking) return "Verifica magnet";
      if (torrent.active) return torrent.peers_connected ? "Ricezione metadati" : "Ricerca peer";
      return torrent.open ? "In attesa di avvio" : "Ricerca ferma";
    }
    if (torrent.verify_only && !torrent.checking) return torrent.verification_ready
      ? "Verifica conclusa · in attesa di conferma" : "In attesa di verifica";
    switch (category(torrent)) {
      case "checking":
        if (torrent.check_phase === "initial") return "Verifica iniziale";
        if (incrementalCheck(torrent)) return summary.incremental_policy_supported === true
          ? "Verifica incrementale" : "Verifica finale";
        return torrent.check_phase === "final" ? "Verifica finale" : "Verifica pezzi";
      case "paused": return torrent.open === false ? "Arrestato" : "In pausa";
      case "seed": return "In condivisione";
      default:
        if (torrent.metadata_pending) return "Ricerca metadati";
        return torrent.download_bps > 0 ? "In download" : "In attesa di dati";
    }
  }

  function timeRemaining(torrent) {
    const remaining = torrent.size_bytes - torrent.done_bytes;
    return category(torrent) === "download" && remaining > 0 && torrent.download_bps > 0
      ? remaining / torrent.download_bps : null;
  }

  function message(text, error = false) {
    state.textContent = text || "";
    state.dataset.state = error ? "error" : "notice";
    state.hidden = !text;
  }

  function errorMessage(error) {
    return error.status === 413 ? "Il file supera il limite di " + bytes(torrentFileLimit()) + "." : error.message;
  }

  function selectedTorrent() {
    return entries.find(entry => entry.torrent.hash === selected)?.torrent;
  }

  function setBusy(active) {
    busy = active;
    const torrent = selectedTorrent();
    const started = torrent?.started || torrent?.active;
    const name = torrent ? torrentLabel(torrent) : "";
    writeText(commandTarget, name ? "Selezionato · " + name : "Nessun torrent selezionato");
    view.setAttribute("aria-busy", String(active));
    find("reload").disabled = active;
    find("open-add").disabled = active || !available;
    find("pages").hidden = !visited.length && nextOffset === null;
    find("previous").disabled = active || !visited.length;
    find("next").disabled = active || nextOffset === null;
    view.querySelectorAll(".torrent-detail-control")
      .forEach(control => { control.disabled = active || !available || protectedSession(torrent) || !!torrent?.metadata_only; });
    updateAddForm();
    for (const control of controls) {
      const action = control.dataset.torrentCommand;
      if (action === "cancel") {
        control.hidden = summary.cleanup_supported !== true;
        control.disabled = control.hidden || active || !available || !torrent || torrent.complete ||
          torrent.verify_only || torrent.metadata_only || torrent.metadata_pending || protectedSession(torrent);
        continue;
      }
      if (action === "resume" && torrent?.metadata_only) {
        const pending = torrent.metadata_pending;
        control.disabled = active || !available || !automaticImport() || protectedSession(torrent) ||
          torrent.checking || (pending && (torrent.active || torrent.open !== false));
        writeText(control.lastChild, pending ? "Riprova ricerca" : "Avvia download");
        continue;
      }
      control.disabled = active || !available || !torrent ||
        (torrent.metadata_only && action !== "remove") ||
        (action === "resume" && (started || torrent.checking || protectedSession(torrent) ||
          (torrent.verify_only && !torrent.verification_ready))) ||
        (action === "pause" && !started) ||
        (action === "stop" && torrent.open === false && !started && !torrent.checking) ||
        (action === "recheck" && (torrent.checking || protectedSession(torrent))) ||
        (action === "remove" && hash(torrent.protected_by) && !hash(torrent.superseded_by));
      if (action === "resume") {
        const label = torrent?.verify_only ? "Avvia download" : torrent?.open && !started ? "Riprendi" : "Avvia";
        writeText(control.lastChild, label);
      }
    }
  }

  function torrentLabel(torrent) {
    return torrent.name ? torrent.name + " · " + torrent.hash.slice(0, 8).toUpperCase() : torrent.hash;
  }

  function actionButton(label, handler) {
    const button = node("button", label);
    button.type = "button";
    button.className = "button";
    button.addEventListener("click", handler);
    return button;
  }

  const columns = [
    ["name", "Nome / progresso", torrent => torrent.name || torrent.hash],
    ["download", "↓ Download", torrent => torrent.download_bps],
    ["upload", "↑ Upload", torrent => torrent.upload_bps],
    ["eta", "Rimanente", timeRemaining],
    ["peers", "Peer / seed", torrent => torrent.peers_connected],
    ["ratio", "Ratio", torrent => torrent.ratio_milli],
    ["priority", "Priorità", torrent => torrent.priority],
  ];

  function table(container, labels) {
    const list = node("table");
    const head = list.createTHead().insertRow();
    for (const label of labels) {
      const cell = node("th");
      cell.scope = "col";
      cell.append(label);
      head.append(cell);
    }
    container.replaceChildren(list);
    return list.createTBody();
  }

  function compare(a, b) {
    const column = columns.find(([key]) => key === sort.key);
    if (!column) return 0;
    const left = column[2](a.torrent);
    const right = column[2](b.torrent);
    if (typeof left === "string" && typeof right === "string") {
      return sort.direction * left.localeCompare(right, "it", {numeric: true});
    }
    if (!finite(left)) return finite(right) ? 1 : 0;
    if (!finite(right)) return -1;
    return sort.direction * (left - right);
  }

  function accepts(entry) {
    const text = search.value.trim().toLocaleLowerCase("it");
    const torrent = entry.torrent;
    return (filter === "all" || category(torrent) === filter) &&
      (torrent.name || torrent.hash).toLocaleLowerCase("it").includes(text);
  }

  function redrawOrder() {
    const tbody = queue.querySelector("tbody");
    if (!tbody) {
      find("no-results").hidden = true;
      return;
    }
    const ordered = [...entries].sort(compare);
    for (const [index, entry] of ordered.entries()) {
      if (tbody.children[index] !== entry.row) tbody.insertBefore(entry.row, tbody.children[index] || null);
      entry.row.hidden = !accepts(entry);
    }
    find("no-results").hidden = ordered.some(entry => !entry.row.hidden);
    if (!ordered.some(entry => !entry.row.hidden && entry.torrent.hash === selected))
      select(ordered.find(entry => !entry.row.hidden)?.torrent.hash ?? null);
    for (const th of queue.querySelectorAll("th")) {
      const key = th.querySelector("button")?.dataset.sort;
      th.setAttribute("aria-sort", key === sort.key ? (sort.direction > 0 ? "ascending" : "descending") : "none");
    }
    filters.forEach(button => {
      const value = button.dataset.torrentFilter;
      const label = {all: "Tutti", download: "Download", seed: "Seeding", paused: "In pausa", checking: "Verifica"}[value];
      const count = value === "all" ? entries.length : entries.filter(entry => category(entry.torrent) === value).length;
      button.textContent = label + " (" + count + ")";
      button.setAttribute("aria-pressed", String(value === filter));
    });
  }

  function newEntry(rows, torrent) {
    const row = rows.insertRow();
    const nameCell = row.insertCell();
    nameCell.className = "torrent-activity";
    const name = actionButton("", () => select(entry.torrent.hash));
    name.className = "torrent-name";
    const bar = node("div");
    bar.className = "torrent-progress";
    const meter = node("progress");
    const percentage = node("small");
    bar.append(meter, percentage);
    const sizes = node("small");
    const logical = node("small");
    logical.className = "torrent-logical-progress";
    logical.hidden = true;
    nameCell.append(name, bar, sizes, logical);
    const down = row.insertCell();
    down.dataset.stat = "down";
    const up = row.insertCell();
    up.dataset.stat = "up";
    const entry = {torrent, row, name, bar, meter, percentage, sizes, logical, down, up,
      eta: row.insertCell(), peers: row.insertCell(), ratio: row.insertCell(), priority: row.insertCell()};
    row.addEventListener("click", event => {
      if (event.target !== name) select(entry.torrent.hash);
    });
    return entry;
  }

  function updateEntry(entry, torrent) {
    entry.torrent = torrent;
    const name = torrent.name || torrent.hash;
    writeText(entry.name, name);
    entry.row.dataset.selected = String(torrent.hash === selected);
    entry.name.setAttribute("aria-pressed", entry.row.dataset.selected);
    const checking = torrent.checking && !protectedSession(torrent);
    const payload = payloadBytes(torrent);
    const padded = payload !== null && payload < torrent.size_bytes;
    const valid = progress(torrent);
    const fraction = checking ? verificationProgress(torrent) : valid;
    entry.bar.hidden = fraction === null && !checking;
    entry.bar.dataset.checking = String(checking);
    if (fraction === null) {
      entry.meter.removeAttribute("value");
      writeText(entry.percentage, "");
    } else {
      entry.meter.max = 1;
      entry.meter.value = fraction;
      writeText(entry.percentage, Math.floor(fraction * 100) + "%");
    }
    entry.meter.setAttribute("aria-label", (checking ? "Avanzamento verifica di "
      : padded ? "Avanzamento logico di " : "Avanzamento di ") + name);
    const done = valid === null ? "" : bytes(Math.min(torrent.done_bytes, torrent.size_bytes)) + " / " + bytes(torrent.size_bytes);
    const sizes = padded ? bytes(payload) + " di contenuto · " : done ? done + (checking ? " validi · " : " · ") : "";
    writeText(entry.sizes, sizes + status(torrent));
    writeText(entry.logical, padded && done ? done + " logici validi" : "");
    entry.logical.hidden = !entry.logical.textContent;
    writeText(entry.down, rate(torrent.download_bps));
    writeText(entry.up, rate(torrent.upload_bps));
    const remaining = timeRemaining(torrent);
    writeText(entry.eta, remaining === null ? "—" : eta(remaining));
    entry.eta.title = padded && remaining !== null ? "Stima basata sui byte logici, incluso il padding virtuale." : "";
    writeText(entry.peers, number(torrent.peers_connected) + " / " + number(torrent.peers_complete));
    writeText(entry.ratio, ratio(torrent.ratio_milli));
    writeText(entry.priority, priorities[torrent.priority] ?? "n.d.");
  }

  function renderQueue(torrents) {
    for (const key of detailCounts.keys()) {
      if (!torrents.some(torrent => torrent.hash === key)) detailCounts.delete(key);
    }
    if (!torrents.length) {
      entries = [];
      selected = null;
      const paragraph = node("p", offset ? "Nessun torrent in questa pagina." : "La coda è vuota.");
      paragraph.className = "torrent-empty";
      queue.replaceChildren(paragraph);
    } else {
      if (entries.length !== torrents.length || entries.some((entry, index) => entry.torrent.hash !== torrents[index].hash)) {
        const headers = columns.map(([key, label]) => {
          const button = actionButton(label, () => {
            sort = {key, direction: sort.key === key ? -sort.direction : 1};
            redrawOrder();
          });
          button.dataset.sort = key;
          return button;
        });
        const rows = table(queue, headers);
        entries = torrents.map(torrent => newEntry(rows, torrent));
      }
      if (!torrents.some(torrent => torrent.hash === selected)) {
        selected = torrents[0].hash;
        tab = "general";
      }
      torrents.forEach((torrent, index) => updateEntry(entries[index], torrent));
    }
    redrawOrder();
    renderInspector();
    renderConnectivity();
  }

  function grid(items) {
    const list = node("dl");
    list.className = "torrent-details-grid";
    for (const [label, value] of items) {
      const item = node("div");
      item.append(node("dt", label), node("dd", value));
      list.append(item);
    }
    return list;
  }

  function priorityEditor(torrent, current, action, extra = {}) {
    const menu = node("select");
    menu.className = "torrent-detail-control";
    menu.setAttribute("aria-label", action === "queue" ? "Priorità torrent" : "Priorità file");
    const labels = action === "queue" ? priorities : ["Salta", "Normale", "Alta"];
    for (const [value, label] of labels.entries()) {
      const option = node("option", label);
      option.value = String(value);
      menu.append(option);
    }
    menu.value = String(current);
    menu.disabled = busy || !available || protectedSession(torrent) || !!torrent.metadata_only;
    menu.addEventListener("change", () => post(action, {hash: torrent.hash, ...extra, priority: Number(menu.value)}));
    return menu;
  }

  function renderGeneral(torrent) {
    let warning = details.querySelector(".torrent-entry-warning");
    if (!warning) {
      warning = node("p", "rTorrent segnala un problema. Controlla i tracker e la destinazione.");
      warning.className = "torrent-entry-warning";
      details.append(warning);
    }
    warning.hidden = !torrent.has_message;
    let verification = details.querySelector(".torrent-verification");
    if (!verification) {
      verification = node("div");
      verification.className = "torrent-verification";
      const meter = node("progress");
      meter.setAttribute("aria-label", "Avanzamento verifica");
      verification.append(node("strong"), node("span"), meter);
      details.append(verification);
    }
    verification.hidden = !torrent.checking || protectedSession(torrent);
    if (!verification.hidden) {
      const [label, percentage, meter] = verification.children;
      const fraction = verificationProgress(torrent);
      writeText(label, status(torrent));
      writeText(percentage, fraction === null ? "" : Math.floor(fraction * 100) + "%");
      if (fraction === null) meter.removeAttribute("value");
      else {
        meter.max = 1;
        meter.value = fraction;
      }
    }
    let list = details.querySelector("dl");
    if (!list) {
      list = grid([["Stato", ""], ["Dimensione", ""], ["Dimensione logica", ""], ["Padding virtuale", ""],
        ["Peer connessi", ""], ["Ratio", ""],
        ["Destinazione", ""], ["Dati validi", ""], ["Scaricato dalla rete", ""],
        ["Dati da scaricare", ""], ["Verifica finale", ""], ["Modalità effettiva", ""],
        ["Motivo della verifica completa", ""], ["Volume pianificato", ""], ["Priorità", ""]]);
      list.querySelector("div:last-child dd").append(priorityEditor(torrent, torrent.priority, "queue"));
      details.append(list);
    }
    const fields = list.querySelectorAll("dd");
    const payload = payloadBytes(torrent);
    const padded = payload !== null && payload < torrent.size_bytes;
    const dimensions = [bytes(payload ?? torrent.size_bytes), padded ? bytes(torrent.size_bytes) : "",
      padded ? bytes(torrent.size_bytes - payload) : ""];
    const remaining = torrent.checking ? "Da determinare" : finite(torrent.done_bytes) && finite(torrent.size_bytes)
      ? bytes(Math.max(0, torrent.size_bytes - torrent.done_bytes)) : "n.d.";
    const experimental = summary.incremental_policy_supported === true;
    const completion = !experimental && torrent.completion_policy === "incremental" ? ""
      : completionLabels.get(torrent.completion_policy) ?? "";
    const mode = experimental && torrent.completion_mode !== "inherit" ? completionLabels.get(torrent.completion_mode) ?? "" : "";
    const fallback = experimental && typeof torrent.completion_fallback === "string" && torrent.completion_fallback
      ? completionFallbacks.get(torrent.completion_fallback) ?? "Motivo non specificato" : "";
    const volume = mode && Number.isSafeInteger(torrent.completion_bytes) && torrent.completion_bytes >= 0 &&
        Number.isSafeInteger(torrent.size_bytes) && torrent.completion_bytes <= torrent.size_bytes
      ? bytes(torrent.completion_bytes) : "";
    const diagnostics = [completion, mode, fallback, volume];
    const values = [status(torrent), ...dimensions, number(torrent.peers_connected),
      ratio(torrent.ratio_milli), torrent.directory || "n.d.", bytes(torrent.done_bytes),
      bytes(torrent.downloaded_bytes), remaining, ...diagnostics];
    fields.forEach((field, index) => {
      if (index < values.length && field.textContent !== values[index]) field.textContent = values[index];
    });
    writeText(fields[1].previousElementSibling, payload === null ? "Dimensione" : "Dimensione dei file");
    fields[2].parentElement.hidden = fields[3].parentElement.hidden = !padded;
    writeText(fields[7].previousElementSibling, padded ? "Dati logici validi" : "Dati validi");
    writeText(fields[9].previousElementSibling, padded ? "Dati logici rimanenti" : "Dati da scaricare");
    diagnostics.forEach((value, index) => {
      fields[values.length - diagnostics.length + index].parentElement.hidden = !value;
    });
    const verified = torrent.complete === true && !torrent.checking;
    writeText(fields[values.length - 1].previousElementSibling, verified ? "Volume verificato" : "Volume pianificato");
    const priority = fields[values.length].querySelector("select");
    if (priority.value !== String(torrent.priority)) priority.value = String(torrent.priority);
  }

  function bandwidthChart() {
    const wrap = node("figure");
    wrap.className = "torrent-meter";
    wrap.append(node("figcaption", "Velocità complessiva · ultimi " + history.length + " campioni"));
    const canvas = node("canvas");
    canvas.width = 750;
    canvas.height = 85;
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "Andamento recente del download e dell’upload");
    wrap.append(canvas);
    const context = canvas.getContext("2d");
    if (!context || history.length < 2) return wrap;
    const colors = getComputedStyle(view);
    const ceiling = Math.max(1, ...history.flat());
    [colors.getPropertyValue("--accent"), colors.getPropertyValue("--traffic-tx")].forEach((color, column) => {
      context.beginPath();
      context.strokeStyle = color;
      context.lineWidth = 2;
      history.forEach((sample, index) => {
        const x = 1 + index * (canvas.width - 2) / (history.length - 1);
        const y = canvas.height - 2 - sample[column] * (canvas.height - 4) / ceiling;
        index ? context.lineTo(x, y) : context.moveTo(x, y);
      });
      context.stroke();
    });
    return wrap;
  }

  function renderStats(torrent) {
    const stats = grid([["Scaricato dal torrent", bytes(torrent.downloaded_bytes)],
      ["Inviato dal torrent", bytes(torrent.uploaded_bytes)], ["Ratio", ratio(torrent.ratio_milli)],
      ["Sessione · scaricato", bytes(summary.downloaded_bytes)],
      ["Sessione · inviato", bytes(summary.uploaded_bytes)]]);
    details.replaceChildren(stats);
    if (history.length >= 2) details.append(bandwidthChart());
  }

  function renderInspector() {
    const torrent = selectedTorrent();
    inspector.hidden = !torrent;
    tabs.forEach(button => {
      const active = button.dataset.torrentTab === tab;
      button.setAttribute("aria-selected", String(active));
      button.tabIndex = active ? 0 : -1;
    });
    details.setAttribute("aria-labelledby", "torrent-tab-" + tab);
    if (!torrent) return;
    writeText(find("selection"), torrent.name || torrent.hash);
    const identity = find("selection-hash");
    identity.hidden = !torrent.name;
    writeText(identity, torrent.name ? torrent.hash.slice(0, 8).toUpperCase() : "");
    if (details.dataset.hash !== torrent.hash || details.dataset.tab !== tab) {
      details.replaceChildren();
      details.dataset.hash = torrent.hash;
      details.dataset.tab = tab;
    }
    if (tab === "general") renderGeneral(torrent);
    if (tab === "stats") renderStats(torrent);
  }

  function select(value) {
    if (selected === value) return;
    detailController?.abort();
    selected = value;
    tab = "general";
    for (const entry of entries) {
      entry.row.dataset.selected = String(entry.torrent.hash === selected);
      entry.name.setAttribute("aria-pressed", entry.row.dataset.selected);
    }
    renderInspector();
    renderConnectivity();
    setBusy(busy);
  }

  function renderDetailTable(data, torrent, type, offset) {
    const formats = {
      files: [["Nome", "Dimensione", "Progresso", "Priorità"], file => {
        if (file.padding === true) {
          const label = node("span", file.path);
          label.append(node("small", "Padding virtuale"));
          return [label, bytes(file.size_bytes), "—", "—"];
        }
        return [file.path, bytes(file.size_bytes),
          file.size_bytes === 0 ? "100%" : file.size_chunks > 0 && finite(file.completed_chunks)
            ? number(Math.min(100, file.completed_chunks * 100 / file.size_chunks)) + "%" : "n.d.",
          Number.isSafeInteger(file.index) ? priorityEditor(torrent, file.priority, "file-priority", {index: file.index}) : "n.d."];
      }],
      peers: [["Indirizzo", "Client", "Progresso", "Ricezione", "Invio", "Connessione"],
        peer => [peer.address + ":" + peer.port, peer.client || "n.d.",
          finite(peer.progress_percent) ? number(peer.progress_percent) + "%" : "n.d.",
          rate(peer.download_bps), rate(peer.upload_bps),
          peer.incoming === true ? "Entrante" : peer.incoming === false ? "Uscente" : "n.d."]],
      trackers: [["Tracker", "Stato", "Ultimo successo", "Ultimo errore", "Seed / peer"],
        tracker => [tracker.endpoint, tracker.enabled === false ? "Disattivato" : tracker.busy ? "In corso" : "Attivo",
          tracker.last_success > 0 ? new Date(tracker.last_success * 1000).toLocaleString("it-IT") : "n.d.",
          tracker.last_failure > 0 ? new Date(tracker.last_failure * 1000).toLocaleString("it-IT") : "n.d.",
          number(tracker.seeders) + " / " + number(tracker.leechers)]],
    };
    if (!Array.isArray(data[type])) throw new Error("Dettaglio rTorrent non disponibile.");
    if (!data[type].length) {
      details.replaceChildren(node("p", {files: "Nessun file disponibile.", peers: "Nessun peer connesso.",
        trackers: "Nessun tracker disponibile."}[type]));
    } else {
      const wrapper = node("div");
      wrapper.className = "table-wrap";
      wrapper.tabIndex = 0;
      wrapper.setAttribute("role", "region");
      wrapper.setAttribute("aria-label", tabs.find(button => button.dataset.torrentTab === type).textContent);
      const [labels, format] = formats[type];
      const rows = table(wrapper, labels);
      for (const item of data[type]) {
        const row = rows.insertRow();
        for (const value of format(item)) row.insertCell().append(value ?? "n.d.");
      }
      details.replaceChildren(wrapper);
    }
    if (type === "trackers" && data[type].length) {
      const announce = actionButton("Riannuncia", () => post("announce", {hash: torrent.hash}));
      announce.className = "torrent-detail-control";
      announce.disabled = busy || !available;
      details.append(announce);
    }
    if (type !== "files" && !offset && !data.truncated) {
      const current = detailCounts.get(torrent.hash) ?? {};
      if (type === "peers") current.incoming = data.peers.filter(peer => peer.incoming === true).length;
      else {
        const enabled = data.trackers.filter(tracker => tracker.enabled === true);
        current.trackers = enabled.length;
        current.trackersOk = enabled.filter(tracker => tracker.last_success > 0 &&
          tracker.last_success >= (tracker.last_failure || 0)).length;
      }
      detailCounts.set(torrent.hash, current);
      renderConnectivity();
    }
    if (offset > 0 || data.truncated) {
      const pagination = node("div");
      pagination.className = "form-actions";
      if (offset > 0) pagination.append(actionButton("Prima pagina", () => loadDetails()));
      if (Number.isSafeInteger(data.next_offset) && data.next_offset > offset)
        pagination.append(actionButton("Successivi", () => loadDetails(data.next_offset)));
      details.append(pagination);
    }
  }

  function renderPieces(data) {
    if (!Array.isArray(data.groups) || !data.groups.length) {
      details.replaceChildren(node("p", "Mappa pezzi non disponibile."));
      return;
    }
    const map = node("div");
    map.className = "torrent-piece-map";
    map.setAttribute("aria-hidden", "true");
    for (const group of data.groups.slice(0, 256)) {
      const cell = node("span");
      const done = group.count > 0 ? Math.min(1, group.completed / group.count) : 0;
      cell.dataset.piece = String(done > 0);
      if (finite(done) && done > 0) cell.style.opacity = String(0.25 + 0.75 * done);
      map.append(cell);
    }
    details.replaceChildren(node("p", number(data.completed) + " / " + number(data.total) + " pezzi completati"), map);
  }

  async function loadDetails(offset = 0) {
    detailController?.abort();
    const torrent = selectedTorrent();
    const type = tab;
    if (!torrent || type === "general" || type === "stats" || !visible()) return;
    const controller = new AbortController();
    detailController = controller;
    details.replaceChildren(node("p", "Caricamento…"));
    try {
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]);
      const body = offset ? {hash: torrent.hash, offset} : {hash: torrent.hash};
      const data = await window.revivalDashboard.request(base + "?action=" + type, body, signal);
      if (controller.signal.aborted || selected !== torrent.hash || tab !== type) return;
      if (type === "pieces") renderPieces(data);
      else renderDetailTable(data, torrent, type, offset);
    } catch (error) {
      if (!controller.signal.aborted) details.replaceChildren(node("p", errorMessage(error)));
    }
  }

  function activateTab(button, focus = false) {
    tab = button.dataset.torrentTab;
    if (focus) button.focus();
    renderInspector();
    loadDetails();
  }

  function visible() {
    return activeView && window.revivalDashboard.canRead();
  }

  function cancelPoll() {
    clearTimeout(pollTimer);
    pollController?.abort();
  }

  function schedulePoll() {
    clearTimeout(pollTimer);
    if (!visible() || busy || pollController) return;
    const active = available && (summary.active > 0 ||
      entries.some(({torrent}) => torrent.active || torrent.started || torrent.checking));
    const delay = period.value === "auto" ? (active ? 15_000 : 30_000) : Number(period.value);
    pollTimer = setTimeout(poll, available ? delay : Math.max(30_000, delay));
  }

  async function poll() {
    if (!visible() || busy || pollController) return;
    const controller = new AbortController();
    pollController = controller;
    try {
      pollReading = refresh(offset, controller.signal);
      await pollReading;
    } finally {
      pollController = null;
      pollReading = undefined;
      if (!busy) setBusy(false);
      schedulePoll();
    }
  }

  function updateSummary(data) {
    summary = data.summary || {};
    if (!data.summary && offset === 0 && !data.truncated) {
      summary = {
        download_bps: data.torrents.reduce((total, torrent) => total + torrent.download_bps, 0),
        upload_bps: data.torrents.reduce((total, torrent) => total + torrent.upload_bps, 0),
        active: data.torrents.filter(torrent => torrent.active).length,
        total: data.torrents.length,
      };
    }
    find("down").textContent = rate(summary.download_bps);
    find("up").textContent = rate(summary.upload_bps);
    find("active").textContent = number(summary.active) + " / " + number(summary.total);
    if (finite(summary.download_bps) && finite(summary.upload_bps)) {
      history.push([summary.download_bps, summary.upload_bps]);
      if (history.length > 60) history.shift();
    }
  }

  async function refresh(page = offset, background) {
    try {
      const timeout = AbortSignal.timeout(7000);
      const signal = background ? AbortSignal.any([timeout, background]) : timeout;
      const data = await window.revivalDashboard.request(page ? base + "?offset=" + page : base, undefined, signal);
      if (background?.aborted) return false;
      if (!Array.isArray(data.torrents) || data.torrents.some(torrent => !hash(torrent.hash)))
        throw new Error("Risposta rTorrent non valida.");
      offset = page;
      nextOffset = Number.isSafeInteger(data.next_offset) && data.next_offset > offset ? data.next_offset : null;
      updateSummary(data);
      renderQueue(data.torrents);
      if (!available && state.dataset.state === "error") message("");
      available = true;
      const service = find("service");
      service.textContent = "Operativo";
      service.dataset.state = "online";
      const now = new Date();
      sampleTime.dateTime = now.toISOString();
      sampleTime.textContent = timeFormat.format(now);
      sample.hidden = false;
      return true;
    } catch (error) {
      if (background?.aborted || error.name === "AbortError") return false;
      available = false;
      const service = find("service");
      service.textContent = sample.hidden ? "Indisponibile" : "Dati precedenti";
      service.dataset.state = "stale";
      message(sample.hidden ? errorMessage(error) :
        "Coda non aggiornata. Sono visibili gli ultimi dati ricevuti.", true);
      return false;
    }
  }

  async function run(operation, reportFailure = error => message(errorMessage(error), true), continueOpenImport = false) {
    if (busy || (!visible() && !(continueOpenImport && addPanel.open && !view.hidden))) return;
    cancelPoll();
    setBusy(true);
    try {
      if (pollReading) await pollReading;
      await operation();
    } catch (error) {
      reportFailure(error);
    } finally {
      setBusy(false);
      schedulePoll();
    }
  }

  function showRemoval(torrent, preview) {
    pendingRemoval = {hash: torrent.hash};
    if (preview) {
      pendingRemoval.cleanup = true;
      pendingRemoval.confirmation = preview.confirmation;
    }
    const kept = preview?.kept === 1 ? " Un altro file del torrent resterà sul NAS."
      : preview?.kept ? " Altri " + number(preview.kept) + " file del torrent resteranno sul NAS." : "";
    const files = preview?.files === 1 ? "il file creato" : "i " + number(preview?.files ?? 0) + " file creati";
    writeText(find("remove-heading"), preview ? "Annulla download" : "Rimuovi dalla coda");
    writeText(find("remove-description"), preview
      ? "Vuoi rimuovere la voce dalla coda ed eliminare definitivamente " + files + " da questo download?" + kept
      : keepFilesText);
    writeText(find("remove-submit"), preview ? "Elimina " + number(preview.files) + " file" : "Rimuovi sessione");
    writeText(removeDialog.querySelector('[value="cancel"]'), preview ? "Indietro" : "Annulla");
    removeDialog.returnValue = "";
    find("remove-name").textContent = torrentLabel(torrent);
    removeDialog.showModal();
  }

  function post(action, body, headers, verify = false) {
    if (!available) return;
    const adding = action === "add" || action === "add-file" || action === "apply-magnet";
    if (adding) addMessage("");
    run(async () => {
      const timeout = body?.cleanup || action === "add-file" || action === "apply-magnet" ? 60_000 : 20_000;
      const data = await window.revivalDashboard.request(base + "?action=" + action, body, AbortSignal.timeout(timeout), headers);
      if (adding) {
        if (data.accepted !== true || !hash(data.hash)) throw new Error("rTorrent non ha confermato il caricamento.");
        await finishAdd(data.hash, verify ? "Verifica aggiunta alla coda." : action === "add-file"
          ? "Torrent aggiunto alla coda." : "Magnet aggiunto alla coda.");
      } else {
        if (data.accepted !== true) throw new Error("rTorrent non ha confermato il comando.");
        const feedback = {
          resume: body.retry_metadata ? "Riavvio della ricerca richiesto." : "Avvio richiesto.", pause: "Pausa richiesta.", stop: "Arresto richiesto.",
          remove: body?.cleanup ? "Download annullato. File eliminati · " + number(data.removed) + "."
            : "Sessione rimossa. I file restano sul volume.",
        }[action];
        if (await refresh() && feedback) {
          if (action === "remove" && entries.some(entry => entry.torrent.hash === body.hash))
            throw new Error("Il torrent è ancora presente nella coda.");
          message(feedback);
        }
        if (tab === "files" || tab === "trackers") await loadDetails();
      }
    }, adding && addPanel.open ? addFailure : undefined);
  }

  async function finishAdd(infoHash, feedback) {
    showAdd(false);
    visited.length = 0;
    filter = "all";
    search.value = "";
    if (await refresh(0)) {
      const current = entries.find(entry => entry.torrent.hash.toUpperCase() === infoHash.toUpperCase());
      if (current) select(current.torrent.hash);
      message(feedback);
    } else message(feedback + " La coda non è disponibile per l’aggiornamento.", true);
  }

  function setAddSource() {
    const fromFile = find("source-file").checked;
    fileForm.hidden = !fromFile;
    magnetForm.hidden = fromFile;
    addSubmit.setAttribute("form", (fromFile ? fileForm : magnetForm).id);
    updateAddForm();
  }

  function addMessage(text, error = false) {
    writeText(addFeedback, text);
    addFeedback.dataset.state = error ? "error" : "notice";
    addFeedback.hidden = !text;
    if (error && addPanel.open) addFeedback.scrollIntoView({block: "nearest"});
  }

  function clearAddPreview() {
    if (magnetLookup) {
      magnetLookup.controller.abort();
      magnetLookup = null;
    }
    inspectedTorrent = null;
    addCheck.checked = false;
    addSeparate.checked = false;
    addPrevious.replaceChildren();
    addPreview.replaceChildren();
    updateAddForm();
  }

  function automaticImport() {
    return summary.automatic_import_supported === true;
  }

  function updateAddForm() {
    const fromFile = find("source-file").checked;
    const customDirectory = automaticImport() || (fromFile && summary.reuse_supported === true);
    const chooseCompletion = automaticImport() || summary.completion_policy_supported === true;
    const plan = inspectedTorrent?.plan;
    const reviewMagnet = !fromFile && !!plan && plan !== "new";
    addPanel.querySelector(".torrent-source").hidden = reviewMagnet;
    magnetForm.hidden = fromFile || reviewMagnet;
    writeText(find("add-heading"), reviewMagnet
      ? (plan === "reuse" ? "File trovati sul NAS" : "Percorsi condivisi") : "Aggiungi torrent");
    const separate = addSeparate.checked;
    const ambiguous = plan === "ambiguous";
    const choosePrevious = ambiguous && inspectedTorrent.can_update !== false;
    const verify = !separate && (plan === "reuse" || plan === "update");
    const reuseHint = addPreview.querySelector("[data-reuse-hint]");
    if (reuseHint) writeText(reuseHint, separate ? "I file presenti resteranno intatti."
      : addCheck.checked ? "rTorrent controllerà i pezzi senza modificare i file né scaricare dati."
        : "rTorrent verificherà i file e scaricherà le parti mancanti o diverse nella stessa cartella.");
    const disabled = busy || !available;
    const destination = separate ? "" : inspectedTorrent?.directory;

    find("add-directory-row").hidden = !customDirectory;
    find("add-completion-row").hidden = !chooseCompletion;
    addAdvanced.hidden = !customDirectory && !chooseCompletion;
    addContext.hidden = !plan;
    find("add-replace-row").hidden = !choosePrevious || separate;
    find("add-separate-row").hidden = !plan || plan === "new";
    find("add-check-row").hidden = !verify;
    writeText(find("upload-limit"), "fino a " + bytes(torrentFileLimit()));
    writeText(find("destination-label"), destination ? "Cartella di destinazione" : "Cartella base");
    writeText(find("destination"), destination || summary.destination || "Non disponibile");
    addPanel.querySelectorAll("input").forEach(input => { input.disabled = disabled; });
    addDirectory.disabled = disabled || !customDirectory;
    addCompletion.disabled = disabled || !chooseCompletion;
    addPrevious.disabled = disabled || !!magnetLookup || !choosePrevious || separate;
    addSeparate.disabled = disabled || !!magnetLookup;
    addCheck.disabled = disabled || !!magnetLookup || !verify;
    find("close-add").disabled = busy;
    writeText(find("close-add"), !fromFile && automaticImport() ? "Chiudi" : "Annulla");
    addSubmit.disabled = disabled || !!magnetLookup || (ambiguous && !separate && (!choosePrevious || !addPrevious.value));
    writeText(addSubmit, magnetLookup ? "Ricerca metadati…" : separate ? "Scarica in una cartella separata"
      : ambiguous ? "Controlla i percorsi" : verify && addCheck.checked ? "Avvia verifica dei dati"
        : plan === "update" ? "Avvia aggiornamento" : plan === "reuse" ? "Riutilizza i file" : "Aggiungi torrent");
  }

  function addFailure(error) {
    clearAddPreview();
    const guidance = error.code === "torrent_path_conflict" || error.code === "torrent_files_exist"
      ? "La destinazione è cambiata. Controlla di nuovo i percorsi o scegli un’altra sottocartella."
      : errorMessage(error);
    addMessage(guidance, true);
  }

  function readAddDirectory() {
    const directory = addDirectory.disabled ? "" : addDirectory.value.trim();
    if (directory && directory.split("/").some(part => !part || part === "." || part === "..")) {
      addAdvanced.open = true;
      addMessage("Indica una sottocartella relativa, ad esempio Raccolta/Versione.", true);
      addDirectory.focus();
      return null;
    }
    return directory;
  }

  function torrentFileLimit() {
    return summary.reuse_supported === true || automaticImport() ? 8 * mib : mib;
  }

  function completionOptions() {
    return automaticImport() || summary.completion_policy_supported === true
      ? {completion: addCompletion.checked ? "full" : "standard"} : {};
  }

  function importOptions() {
    const directory = readAddDirectory();
    if (directory === null) return;
    const separate = !!inspectedTorrent && addSeparate.checked;
    const previous = !separate && (inspectedTorrent?.previous || addPrevious.value);
    const verifying = inspectedTorrent?.plan === "reuse" || inspectedTorrent?.plan === "update";
    return {mode: "auto", verify_only: !separate && verifying && addCheck.checked, ...completionOptions(),
      ...(directory ? {directory} : {}), ...(previous ? {previous} : {}), ...(separate ? {separate: true} : {})};
  }

  function fileHeader(options) {
    const encoded = JSON.stringify(options).replace(/[^\x20-\x7e]/g,
      char => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
    if (encoded.length > 1024) {
      addAdvanced.open = true;
      throw new Error("La sottocartella indicata è troppo lunga.");
    }
    return {"X-Revival-Torrent-Options": encoded};
  }

  function importRequest(action, source, options, signal = AbortSignal.timeout(60_000)) {
    const path = base + "?action=" + action;
    return source.file ? window.revivalDashboard.request(path, source.file, signal, fileHeader(options))
      : window.revivalDashboard.request(path, {hash: source.hash, ...options}, signal);
  }

  function showImportPlan(plan) {
    inspectedTorrent = plan;
    const title = node("h3", plan.name);
    const payload = payloadBytes(plan);
    const padded = payload !== null && payload < plan.size_bytes;
    const size = node("p", bytes(payload ?? plan.size_bytes) + (padded ? " di contenuto" : "") + " · " + number(plan.file_count) + " file");
    addPreview.replaceChildren(title, size);
    if (padded) {
      const logical = node("p", bytes(plan.size_bytes) + " logici · " + bytes(plan.size_bytes - payload) + " di padding virtuale");
      logical.className = "field-hint";
      addPreview.append(logical);
    }
    if (plan.existing_files > 0)
      addPreview.append(node("p", "File sul NAS · " + number(plan.existing_files) + " su " + number(plan.file_count)));
    if (plan.plan === "reuse") {
      addPreview.append(node("p", "Anche un download interrotto può lasciare file vuoti o incompleti."));
      const hint = node("p");
      hint.dataset.reuseHint = "";
      addPreview.append(hint);
    }
    addPrevious.replaceChildren();
    if (plan.conflicts.length) {
      const label = node("p", "Percorsi condivisi");
      label.dataset.conflicts = "";
      const list = node("ul");
      for (const conflict of plan.conflicts.slice(0, 4))
        list.append(node("li", torrentLabel(conflict) + " · " + number(conflict.shared_files) + " file"));
      if (plan.conflicts.length > 4) list.append(node("li", "Altre sessioni · " + number(plan.conflicts.length - 4)));
      addPreview.append(label, list);
    }
    if (plan.plan === "update") {
      const suspension = plan.conflicts.length > 1 ? "Le sessioni coinvolte verranno sospese"
        : "La sessione precedente verrà sospesa";
      const warning = node("p", suspension + " anche se scegli la sola verifica. " +
        "Il download modifica i file sul posto. Se interrotto, può lasciare incompleta la versione precedente.");
      warning.dataset.conflicts = "";
      addPreview.append(warning);
    } else if (plan.plan === "ambiguous" && plan.can_update !== false) {
      const placeholder = node("option", "Scegli una sessione");
      placeholder.value = "";
      placeholder.disabled = true;
      addPrevious.append(placeholder);
      for (const conflict of plan.conflicts) {
        const candidate = node("option", torrentLabel(conflict));
        candidate.value = conflict.hash.toUpperCase();
        addPrevious.append(candidate);
      }
      addPrevious.value = "";
    } else if (plan.plan === "ambiguous") {
      addPreview.append(node("p", "Una sessione coinvolta è in attesa. Per continuare, usa una cartella separata."));
    }
    addMessage("");
    updateAddForm();
    addContext.scrollIntoView({block: "nearest"});
  }

  function existingTorrent(result) {
    const listed = entries.find(({torrent}) => torrent.hash.toUpperCase() === result.hash.toUpperCase())?.torrent;
    const name = result.name || listed?.name || result.hash.slice(0, 8).toUpperCase();
    const feedback = name + " è già nella coda.";
    if (!listed) return finishAdd(result.hash, feedback);
    showAdd(false);
    filter = "all";
    search.value = "";
    redrawOrder();
    select(listed.hash);
    message(feedback);
  }

  async function completeImport(data, source, options) {
    if ((data.existing === true || data.plan === "existing") && hash(data.hash)) return existingTorrent(data);
    if (data.accepted !== true || !hash(data.hash)) throw new Error("rTorrent non ha confermato il caricamento.");
    await finishAdd(data.hash, options.verify_only ? "Verifica aggiunta alla coda."
      : source.file ? "Torrent aggiunto alla coda." : "Magnet aggiunto alla coda.");
  }

  async function commitImport(source, options, plan) {
    const request = {...options, ...completionOptions()};
    if (plan.previous) request.previous = plan.previous;
    if (plan.confirmation) request.confirmation = plan.confirmation;
    try {
      const data = await importRequest(source.file ? "add-file" : "apply-magnet", source, request);
      await completeImport(data, source, request);
    } catch (error) {
      if (error.code !== "torrent_import_review") throw error;
      const fresh = {...options};
      delete fresh.previous;
      const data = await importRequest(source.file ? "inspect-file" : "inspect-magnet", source, fresh);
      await receiveImportPlan(data, source, fresh, false);
      if (addPanel.open) {
        addMessage("La destinazione è cambiata. Verifica la nuova anteprima.");
        addFeedback.scrollIntoView({block: "nearest"});
      }
    }
  }

  async function receiveImportPlan(data, source, options, startNew = true) {
    if (!hash(data.hash) || (source.hash && source.hash !== data.hash.toUpperCase()))
      throw new Error("Anteprima torrent non disponibile.");
    if (data.plan === "existing") return existingTorrent(data);
    if (!["new", "reuse", "update", "ambiguous"].includes(data.plan) || typeof data.name !== "string" ||
        !finite(data.size_bytes) || !finite(data.file_count) || !finite(data.existing_files) ||
        typeof data.directory !== "string" || !Array.isArray(data.conflicts) ||
        data.conflicts.some(conflict => !hash(conflict.hash) || !finite(conflict.shared_files)) ||
        (["update", "reuse"].includes(data.plan) && (typeof data.confirmation !== "string" || !data.confirmation)) ||
        (data.plan === "update" && !hash(data.previous)))
      throw new Error("Anteprima torrent non disponibile.");
    const plan = {...data, ...source, previous: hash(data.previous) ? data.previous.toUpperCase() : undefined,
      requestedDirectory: options.directory, separate: options.separate === true};
    if (plan.plan === "new" && startNew) return commitImport(source, {...options, verify_only: false}, plan);
    showImportPlan(plan);
  }

  function queueMagnet(infoHash) {
    magnetLookup = null;
    run(() => finishAdd(infoHash, "Magnet in coda. Il download partirà dopo la ricerca se la destinazione è libera."), addFailure, true);
  }

  function startMagnet(torrent) {
    const hash = torrent.hash.toUpperCase();
    const source = {hash, magnet: "magnet:?xt=urn:btih:" + hash};
    run(async () => {
      const result = await importRequest("apply-magnet", source, {start: true});
      if (!result.review) return completeImport(result, source, {});
      const options = {mode: "auto", verify_only: false, completion: result.completion || "standard",
        ...(result.requested_directory ? {directory: result.requested_directory} : {})};
      showAdd(true);
      find("source-magnet").checked = true;
      setAddSource();
      addDirectory.value = options.directory || "";
      addCompletion.checked = options.completion === "full";
      magnetForm.elements.magnet.value = source.magnet;
      await receiveImportPlan(result, source, options, false);
      addSubmit.focus();
    });
  }

  function inspectMagnet(source, options) {
    const controller = new AbortController();
    magnetLookup = {controller};
    addMessage("Controllo del magnet…");
    updateAddForm();
    const signal = () => AbortSignal.any([controller.signal, AbortSignal.timeout(60_000)]);
    const cancelled = () => controller.signal.aborted || !addPanel.open;
    async function check() {
      if (cancelled()) return;
      try {
        if (!source.hash) {
          const prepared = await window.revivalDashboard.request(base + "?action=prepare-magnet",
            {magnet: source.magnet, mode: "auto", start: true, completion: options.completion,
              ...(options.directory ? {directory: options.directory} : {})}, signal());
          if (cancelled()) return;
          if (!hash(prepared.hash)) throw new Error("rTorrent non ha confermato il magnet.");
          if (prepared.existing === true) {
            magnetLookup = null;
            run(() => existingTorrent(prepared), addFailure, true);
            return;
          }
          source.hash = prepared.hash.toUpperCase();
          if (prepared.metadata_pending === true) return queueMagnet(source.hash);
        }
        const result = await importRequest("inspect-magnet", source, options, signal());
        if (cancelled()) return;
        if (result.existing === true) {
          if (!hash(result.hash) || source.hash !== result.hash.toUpperCase()) throw new Error("Magnet non riconosciuto.");
          magnetLookup = null;
          run(() => existingTorrent(result), addFailure, true);
          return;
        }
        if (result.metadata_pending === true) {
          return queueMagnet(source.hash);
        }
        if (result.metadata_pending !== false) throw new Error("Stato dei metadati non disponibile.");
        magnetLookup = null;
        run(() => receiveImportPlan(result, source, options), addFailure, true);
      } catch (error) {
        if (!cancelled()) addFailure(error);
      }
    }
    check();
  }

  function submitAutomatic(source) {
    const options = importOptions();
    if (!options) return;
    const plan = inspectedTorrent;
    const sameSource = plan && (source.file ? plan.file === source.file : plan.magnet === source.magnet);
    if (sameSource && !source.file) source.hash = plan.hash;
    if (sameSource && plan.plan !== "ambiguous" && plan.requestedDirectory === options.directory &&
        plan.separate === !!options.separate && plan.previous === options.previous) {
      run(() => commitImport(source, options, plan), addFailure);
    } else if (source.file) {
      addMessage("Controllo dei percorsi…");
      run(async () => {
        if (sameSource) {
          const data = await importRequest("inspect-file", source, options);
          if (addPanel.open) await receiveImportPlan(data, source, options);
        } else {
          const data = await importRequest("add-file", source, options);
          if (data.review === true && data.accepted === false) await receiveImportPlan(data, source, options, false);
          else await completeImport(data, source, options);
        }
      }, addFailure);
    } else inspectMagnet(source, options);
  }

  function loadFile(file, fromDialog = false) {
    const limit = torrentFileLimit();
    if (!file || file.size < 1 || file.size > limit) {
      const feedback = "Scegli un file .torrent fino a " + bytes(limit) + ".";
      if (fromDialog) addMessage(feedback, true);
      else message(feedback, true);
      return;
    }
    if (automaticImport()) {
      submitAutomatic({file});
      return;
    }
    const directory = fromDialog ? readAddDirectory() : "";
    if (directory === null) return;
    const options = {mode: "new", verify_only: false, ...(fromDialog ? completionOptions() : {}),
      ...(directory ? {directory} : {})};
    try {
      const headers = summary.reuse_supported === true || options.completion ? fileHeader(options) : undefined;
      post("add-file", file, headers);
    } catch (error) {
      addFailure(error);
    }
  }

  function showAdd(open, droppedFile) {
    if (!open) {
      if (addPanel.open) addPanel.close();
      return;
    }
    fileForm.reset();
    magnetForm.reset();
    find("source-file").checked = true;
    addAdvanced.open = false;
    addDirectory.value = "";
    addCompletion.checked = false;
    clearAddPreview();
    addMessage("");
    setAddSource();
    if (droppedFile) {
      const transfer = new DataTransfer();
      transfer.items.add(droppedFile);
      fileForm.elements.torrent.files = transfer.files;
    }
    find("open-add").focus({preventScroll: true});
    addPanel.showModal();
    fileForm.elements.torrent.focus();
  }

  function diagnosticListeners(value) {
    if (!Array.isArray(value)) return "n.d.";
    return value.length ? value.map(item => item.address + ":" + item.port).join(", ") + " · in ascolto" : "Nessun listener";
  }

  function renderConnectivity() {
    if (!networkData || !find("connectivity").open) return;
    const data = networkData;
    const dht = data.dht || {};
    const udp = dht.state === "listening" ? dht.address + ":" + dht.port + " · in ascolto"
      : dht.state === "disabled" ? "DHT disattivata" : "n.d.";
    const scgi = data.scgi?.state === "local-socket" ? "Socket Unix locale" : "n.d.";
    const wan = data.wan?.tcp === "not-verified" || data.wan?.udp === "not-verified" ? "Non verificata" : "n.d.";
    const torrent = selectedTorrent();
    const current = torrent ? detailCounts.get(torrent.hash) : null;
    const trackers = finite(current?.trackers) ? number(current.trackersOk) + " / " +
      number(current.trackers) + " · ultimo esito noto" : "Apri Tracker sul torrent per rilevare gli esiti";
    find("network").replaceChildren(grid([["BitTorrent TCP", diagnosticListeners(data.peer_tcp)], ["DHT UDP", udp],
      ["Raggiungibilità WAN", wan], ["Inoltro router", "Non rilevabile dal NAS"],
      ["Nodi DHT", number(dht.nodes ?? summary.dht_nodes)], ["Tracker del torrent", trackers],
      ["Peer connessi al torrent", number(torrent?.peers_connected)],
      ["Connessioni entranti del torrent", number(current?.incoming)],
      ["SCGI", scgi]]), node("h3", "Esposizione servizi"),
      grid([["Dashboard e Download Station", "HTTPS " + find("web-port").textContent + " · accesso LAN"],
        ["BitTorrent", "Listener peer dedicati"], ["SCGI / XML-RPC", scgi]]));
  }

  async function loadNetwork() {
    if (networkController || !find("connectivity").open || !visible()) return;
    const panel = find("network");
    const button = find("network-refresh");
    const controller = new AbortController();
    networkController = controller;
    button.disabled = true;
    try {
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]);
      const data = await window.revivalDashboard.request(base + "?action=network-status", undefined, signal);
      if (controller.signal.aborted) return;
      networkData = data;
      renderConnectivity();
    } catch (error) {
      if (!controller.signal.aborted) {
        networkData = null;
        panel.replaceChildren(node("p", errorMessage(error)));
      }
    } finally {
      networkController = null;
      button.disabled = false;
    }
  }

  async function loadCryptoStatus() {
    const target = find("crypto-status");
    target.hidden = false;
    try {
      const data = await window.revivalDashboard.request(base + "?action=crypto-status", undefined, AbortSignal.timeout(7000));
      if (data.running === false) target.textContent = "SHA-1 · rTorrent fermo";
      else if (data.requested === true) target.textContent = data.driver_available
        ? "CESA SHA-1 richiesto · driver disponibile" : "CESA SHA-1 richiesto · fallback software";
      else if (data.requested === false) target.textContent = "SHA-1 software";
      else target.textContent = "SHA-1 · stato indisponibile";
    } catch {
      target.textContent = "SHA-1 · stato indisponibile";
    }
  }

  find("previous").addEventListener("click", () => run(async () => {
    if (visited.length && await refresh(visited.at(-1))) visited.pop();
  }));
  find("next").addEventListener("click", () => run(async () => {
    const current = offset;
    if (nextOffset !== null && await refresh(nextOffset)) visited.push(current);
  }));
  find("reload").addEventListener("click", () => run(async () => {
    await Promise.all([refresh(), loadCryptoStatus(), loadNetwork()]);
    await loadDetails();
  }));
  find("open-add").addEventListener("click", () => showAdd(true));
  find("close-add").addEventListener("click", () => showAdd(false));
  addPanel.addEventListener("cancel", event => {
    if (busy) event.preventDefault();
  });
  addPanel.addEventListener("close", () => {
    clearAddPreview();
    addMessage("");
    fileForm.reset();
    magnetForm.reset();
  });
  find("destination-settings").addEventListener("click", () => showAdd(false));
  addPanel.addEventListener("change", event => {
    if (event.target.type === "text") return;
    if ([addPrevious, addSeparate, addCheck, addCompletion].includes(event.target)) {
      updateAddForm();
      return;
    }
    clearAddPreview();
    addMessage("");
    if (event.target.name === "torrent-source") setAddSource();
  });
  for (const input of [addDirectory, magnetForm.elements.magnet]) input.addEventListener("input", () => {
    clearAddPreview();
    addMessage("");
  });
  find("network-refresh").addEventListener("click", loadNetwork);
  find("connectivity").addEventListener("toggle", () => {
    if (find("connectivity").open) loadNetwork();
    else networkController?.abort();
  });
  period.addEventListener("change", () => {
    try { localStorage.setItem("revival-torrent-refresh", period.value); } catch { /* Optional. */ }
    schedulePoll();
  });
  search.addEventListener("input", redrawOrder);
  filters.forEach(button => button.addEventListener("click", () => {
    filter = button.dataset.torrentFilter;
    redrawOrder();
  }));
  tabs.forEach(button => button.addEventListener("click", () => activateTab(button)));
  find("tabs").addEventListener("keydown", event => {
    const index = tabs.indexOf(event.target);
    if (index < 0) return;
    const target = {
      ArrowLeft: tabs[(index - 1 + tabs.length) % tabs.length],
      ArrowRight: tabs[(index + 1) % tabs.length],
      Home: tabs[0],
      End: tabs.at(-1),
    }[event.key];
    if (target) {
      event.preventDefault();
      activateTab(target, true);
    }
  });
  controls.forEach(button => button.addEventListener("click", () => {
    const torrent = selectedTorrent();
    if (!torrent) return;
    const action = button.dataset.torrentCommand;
    if (action === "remove") {
      showRemoval(torrent);
    } else if (action === "cancel") {
      run(async () => {
        const preview = await window.revivalDashboard.request(base + "?action=remove",
          {hash: torrent.hash, cleanup: true}, AbortSignal.timeout(60_000));
        if (!visible() || selectedTorrent()?.hash !== torrent.hash) return;
        if (preview.hash !== torrent.hash || !hash(preview.confirmation) ||
            !Number.isSafeInteger(preview.files) || preview.files < 1 ||
            !Number.isSafeInteger(preview.kept) || preview.kept < 0)
          throw new Error("Impossibile verificare i file da eliminare.");
        showRemoval(torrent, preview);
      });
    } else if (action === "resume" && torrent.metadata_only) {
      if (torrent.metadata_pending) post("resume", {hash:torrent.hash, retry_metadata:true});
      else startMagnet(torrent);
    } else if (action === "resume" && torrent.verify_only && torrent.verification_ready) {
      post("resume", {hash: torrent.hash, confirm_download: true});
    } else {
      post(action, {hash: torrent.hash});
    }
  }));
  removeDialog.addEventListener("close", () => {
    const request = pendingRemoval;
    pendingRemoval = null;
    if (removeDialog.returnValue === "remove" && request) post("remove", request);
  });
  magnetForm.addEventListener("submit", event => {
    event.preventDefault();
    if (addSubmit.disabled) return;
    const magnet = magnetForm.elements.magnet.value.trim();
    if (!magnet.startsWith("magnet:?")) {
      addMessage("Inserisci un link magnet.", true);
      return;
    }
    if (automaticImport()) submitAutomatic({magnet});
    else post("add", {magnet, ...completionOptions()});
  });
  fileForm.addEventListener("submit", event => {
    event.preventDefault();
    if (!addSubmit.disabled) loadFile(fileForm.elements.torrent.files[0], true);
  });
  dropzone.addEventListener("dragover", event => {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = available && !busy ? "copy" : "none";
    dropzone.dataset.drop = String(available && !busy);
  });
  dropzone.addEventListener("dragleave", event => {
    if (!dropzone.contains(event.relatedTarget)) delete dropzone.dataset.drop;
  });
  dropzone.addEventListener("drop", event => {
    event.preventDefault();
    delete dropzone.dataset.drop;
    if (available && !busy) {
      const files = event.dataTransfer.files;
      if (files.length === 1 && (automaticImport() || summary.reuse_supported === true)) showAdd(true, files[0]);
      else if (files.length === 1) loadFile(files[0]);
      else message("Carica un file .torrent alla volta.", true);
    }
  });
  document.addEventListener("revival-view", event => {
    const active = event.detail.administrator === true && event.detail.view === "torrents";
    if (activeView === active) return;
    activeView = active;
    if (activeView) {
      run(() => Promise.all([refresh(), loadCryptoStatus(), loadNetwork()]));
    } else {
      showAdd(false);
      if (removeDialog.open) removeDialog.close();
      cancelPoll();
      detailController?.abort();
      networkController?.abort();
    }
  });
  function suspendReads() {
    cancelPoll();
    detailController?.abort();
    networkController?.abort();
  }
  function resumeReads() {
    if (!visible()) return;
    if (sample.hidden) run(() => Promise.all([refresh(), loadCryptoStatus(), loadNetwork()]));
    else schedulePoll();
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) suspendReads();
    else resumeReads();
  });
  document.addEventListener("revival-session-paused", suspendReads);
  document.addEventListener("revival-session-ready", resumeReads);
})();

// Dashboard module: network-https
(() => {
  const page = document.querySelector('[data-page="https"]');
  const find = selector => page.querySelector(selector);
  const reload = find("#https-reload");
  const listenerForm = find("#https-listener-form");
  const trialPanel = find("#https-listener-trial");
  const countdown = find("#https-listener-countdown");
  const link = find("#https-listener-link");
  const confirm = find("#https-listener-confirm");
  const cancel = find("#https-listener-cancel");
  const listenerMessage = find("#https-listener-message");
  const tlsControls = find("#tls-controls");
  const tlsImport = find("#tls-import");
  const tlsRenew = find("#tls-renew");
  const tlsRestore = find("#tls-restore");
  const tlsMessage = find("#tls-message");
  const tlsMetadata = find("#tls-metadata");
  const tlsTrial = find("#tls-trial");
  const tlsClock = find("#tls-trial-clock");
  const tlsLink = find("#tls-trial-link");
  const tlsConfirm = find("#tls-confirm");
  const tlsCancel = find("#tls-cancel");
  const bindings = {auto: "Interfaccia LAN attiva", eth0: "eth0", eth1: "eth1"};
  const errors = {
    another_trial_active: "C’è già una prova in corso.",
    already_configured: "L’endpoint selezionato è già configurato.",
    bind_not_on_current_lan: "Scegli l’interfaccia o l’indirizzo IPv4 attualmente attivi.",
    use_candidate_https_endpoint: "Apri il pannello sull’endpoint di prova per confermare.",
    candidate_not_active: "Il listener di prova non è ancora attivo.",
    current_listener_unavailable: "Il listener HTTPS autonomo non è ancora disponibile.",
    native_listener_required: "Apri la pagina dal pannello HTTPS con login nativo.",
    autonomous_listener_unavailable: "L’editor richiede il listener HTTPS autonomo.",
    autonomous_policy_unavailable: "Non risulta configurato il listener HTTPS autonomo.",
    observer_busy: "Il pannello sta già cambiando configurazione.",
    invalid_listener: "Porta o interfaccia non ammessa. La porta 2222 è riservata all’accesso SSH.",
    port_in_use: "La porta è già occupata sulla LAN attiva.",
    peer_range_conflict: "Questa porta è riservata all’intervallo BitTorrent salvato. Scegli una porta al di fuori dell’intervallo.",
    peer_policy_unavailable: "Impossibile verificare le porte BitTorrent salvate.",
    trial_not_current: "La prova è scaduta. Rileggi lo stato del pannello.",
    invalid_identity: "Certificato e chiave devono essere validi, corrispondere e coprire il nome o l’IPv4 attivi.",
    legacy_identity: "La gestione TLS richiede l’identità autonoma del dispositivo.",
    renewal_unavailable: "Per rinnovare un certificato importato, carica quello emesso dalla tua autorità.",
    no_backup: "Non è disponibile un certificato precedente.",
  };
  let trial = null;
  let current = null;
  let tls = null;
  let timer;
  let tlsTimer;
  let inFlight = false;

  function ipv4(value) {
    return typeof value === "string" && /^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$/.test(value) &&
      value.split(".").every(part => Number(part) <= 255);
  }

  function port(value) {
    return Number.isInteger(value) && value >= 1024 && value <= 65535;
  }

  function bindAddress() {
    const manual = listenerForm.elements.bind.value === "ipv4";
    find("#https-bind-address").hidden = !manual;
    listenerForm.elements.address.required = manual;
  }

  function activePage() {
    return !document.hidden && !page.closest("[hidden]");
  }

  function trialClock() {
    clearTimeout(timer);
    if (!trial) return;
    const remaining = Math.max(0, Math.ceil((trial.expires - performance.now()) / 1000));
    const starts = Math.max(0, Math.ceil((trial.starts - performance.now()) / 1000));
    const candidate = Number(location.port || 443) === trial.port && !starts;
    countdown.textContent = !remaining ? "Finestra conclusa. Rileggi lo stato del listener." : starts
      ? `Il listener sarà disponibile tra ${starts} s. Dopo averlo aperto, accedi e torna a questa pagina.`
      : `Restano ${remaining} s per confermare dall’endpoint di prova.`;
    confirm.hidden = !candidate || !remaining;
    link.hidden = candidate || starts > 0 || !remaining;
    cancel.hidden = !remaining;
    confirm.disabled = inFlight;
    cancel.disabled = inFlight;
    if (remaining && activePage()) timer = setTimeout(trialClock, 1000);
  }

  function renderListener(data) {
    if (!port(data?.port) || (!Object.hasOwn(bindings, data.bind) && !ipv4(data.bind)))
      throw new Error("Risposta del listener HTTPS non valida.");
    current = data;
    find("#https-endpoint").textContent = `Porta salvata ${data.port} · ${bindings[data.bind] || data.bind}`;
    trial = data.trial;
    if (trial) {
      if (!port(trial.port) || typeof trial.token !== "string" || !/^[a-f0-9]{32}$/.test(trial.token) ||
          !Number.isInteger(trial.seconds_left) || !Number.isInteger(trial.starts_in))
        throw new Error("Prova del listener non valida.");
      const url = new URL(location.href);
      url.protocol = "https:";
      url.port = String(trial.port);
      url.pathname = "/";
      url.search = "";
      url.hash = "network-view/https";
      link.href = url.href;
      trial.starts = performance.now() + trial.starts_in * 1000;
      trial.expires = performance.now() + trial.seconds_left * 1000;
    } else {
      listenerForm.elements.port.value = data.port;
      listenerForm.elements.bind.value = ipv4(data.bind) ? "ipv4" : data.bind;
      listenerForm.elements.address.value = ipv4(data.bind) ? data.bind : "";
      bindAddress();
    }
    listenerForm.hidden = Boolean(trial);
    trialPanel.hidden = !trial;
    trialClock();
  }

  function formatDate(epoch) {
    if (!Number.isSafeInteger(epoch)) return "n.d.";
    const date = new Date(epoch * 1000);
    return Number.isFinite(date.getTime()) ? date.toLocaleString("it-IT", {dateStyle: "medium", timeStyle: "short"}) : "n.d.";
  }

  function renderTls(data) {
    if (!data?.certificate || !["device", "imported"].includes(data.mode))
      throw new Error("Risposta del certificato HTTPS non valida.");
    tls = data;
    const fields = [
      ["Origine", data.mode === "device" ? "CA locale del dispositivo" : "Certificato importato"],
      ["Stato", {valid: "Valido", expired: "Scaduto", future: "Non ancora valido",
        invalid: "Non corrisponde all’endpoint"}[data.certificate.status] || "n.d."],
      ["Inizio validità", formatDate(data.certificate.not_before)],
      ["Scadenza", formatDate(data.certificate.not_after)],
      ["SHA-256", data.certificate.sha256 || "n.d."],
    ];
    if (data.override_rejected)
      fields.push(["Certificato importato", "Inutilizzabile su questo indirizzo o scaduto. È attiva l’identità locale."]);
    tlsMetadata.replaceChildren(...fields.flatMap(([label, value]) => [element("dt", label), element("dd", value)]));
    const candidate = data.trial;
    if (candidate && (!/^[a-f0-9]{32}$/.test(candidate.token) ||
        !Number.isInteger(candidate.seconds_left) || !Number.isInteger(candidate.starts_in)))
      throw new Error("Prova del certificato non valida.");
    if (candidate) {
      candidate.starts = performance.now() + candidate.starts_in * 1000;
      candidate.expires = performance.now() + candidate.seconds_left * 1000;
    }
    tlsControls.hidden = Boolean(candidate);
    tlsTrial.hidden = !candidate;
    tlsRenew.hidden = data.mode !== "device";
    tlsRestore.hidden = !data.rollback_available;
    certificateClock();
  }

  function certificateClock() {
    clearTimeout(tlsTimer);
    const candidate = tls?.trial;
    if (!candidate) return;
    const remaining = Math.max(0, Math.ceil((candidate.expires - performance.now()) / 1000));
    const starts = Math.max(0, Math.ceil((candidate.starts - performance.now()) / 1000));
    tlsClock.textContent = !remaining ? "Finestra conclusa. Rileggi lo stato del certificato." : starts
      ? `Nuova identità tra ${starts} s. Riapri il pannello e accedi per confermare.`
      : `Ripristino automatico tra ${remaining} s senza conferma.`;
    tlsLink.hidden = Boolean(candidate.can_confirm || starts || !remaining);
    tlsConfirm.hidden = !candidate.can_confirm || !remaining;
    tlsCancel.hidden = !remaining;
    tlsConfirm.disabled = inFlight;
    tlsCancel.disabled = inFlight;
    if (remaining && activePage()) tlsTimer = setTimeout(certificateClock, 1000);
  }

  async function panel(kind, action, payload) {
    const isTls = kind === "tls";
    const message = isTls ? tlsMessage : listenerMessage;
    try {
      const data = await window.revivalDashboard.request(`/api/${kind}${action ? `?action=${action}` : ""}`, payload);
      if (isTls) renderTls(data);
      else renderListener(data);
      message.textContent = action === "confirm" ? (isTls ? "Certificato confermato." : "Endpoint confermato e salvato.") :
        action === "cancel" ? "Prova annullata." : action === "renew"
          ? "Certificato rinnovato. Attendi il riavvio del listener." : "";
      return true;
    } catch (error) {
      message.textContent = errors[error.message] || error.message;
      return false;
    }
  }

  async function run(operation) {
    if (inFlight || !activePage()) return;
    inFlight = true;
    page.setAttribute("aria-busy", "true");
    for (const field of page.querySelectorAll("fieldset, button")) field.disabled = true;
    try {
      await operation();
    } finally {
      inFlight = false;
      page.setAttribute("aria-busy", "false");
      for (const field of page.querySelectorAll("fieldset, button")) field.disabled = false;
      trialClock();
      certificateClock();
    }
  }

  function refresh() {
    return run(() => Promise.allSettled([panel("listener"), panel("tls")]));
  }

  listenerForm.elements.bind.addEventListener("change", bindAddress);
  listenerForm.addEventListener("submit", event => {
    event.preventDefault();
    const fields = listenerForm.elements;
    const bind = fields.bind.value === "ipv4" ? fields.address.value.trim() : fields.bind.value;
    if (!current || !port(fields.port.valueAsNumber) || (!Object.hasOwn(bindings, bind) && !ipv4(bind))) {
      listenerMessage.textContent = "Inserisci una porta valida e scegli dove ascoltare.";
      return;
    }
    run(() => panel("listener", "trial", {port: fields.port.valueAsNumber, bind}));
  });
  confirm.addEventListener("click", () => run(() => panel("listener", "confirm", {token: trial.token})));
  cancel.addEventListener("click", () => run(() => panel("listener", "cancel", {token: trial.token})));
  reload.addEventListener("click", refresh);
  tlsRenew.addEventListener("click", () => run(() => panel("tls", "renew", {})));
  tlsConfirm.addEventListener("click", () => run(() => panel("tls", "confirm", {token: tls.trial.token})));
  tlsCancel.addEventListener("click", () => run(() => panel("tls", "cancel", {token: tls.trial.token})));
  tlsLink.addEventListener("click", event => {
    event.preventDefault();
    window.location.reload();
  });
  tlsRestore.addEventListener("click", () => {
    if (tls?.rollback_available && window.confirm("Ripristinare l’identità HTTPS precedente?"))
      run(() => panel("tls", "restore", {}));
  });
  tlsImport.addEventListener("submit", event => {
    event.preventDefault();
    const certificate = tlsImport.elements.certificate.files[0];
    const key = tlsImport.elements.key.files[0];
    if (!certificate || !key) return;
    const bytes = new Blob([certificate, "\n", key]);
    if (bytes.size > 32 * 1024) {
      tlsMessage.textContent = "Certificato e chiave possono occupare insieme fino a 32 KiB.";
      return;
    }
    if (window.confirm("Provare questa identità per le prossime connessioni HTTPS?"))
      run(async () => {
        if (await panel("tls", "import", bytes)) tlsImport.reset();
      });
  });

  document.addEventListener("revival-view", event => {
    clearTimeout(timer);
    clearTimeout(tlsTimer);
    if (event.detail.administrator && event.detail.view === "network-view" && event.detail.page === "https")
      refresh();
  });
  document.addEventListener("visibilitychange", trialClock);
  document.addEventListener("visibilitychange", certificateClock);
})();

// Dashboard module: apps
(() => {
  const form = document.querySelector("#apps-upload");
  if (!form) return;
  const input = document.querySelector("#apps-file");
  const install = document.querySelector("#apps-install");
  const reload = document.querySelector("#apps-refresh");
  const list = document.querySelector("#apps-list");
  const empty = document.querySelector("#apps-empty");
  const preview = document.querySelector("#apps-preview");
  const message = document.querySelector("#apps-message");
  const packageErrors = {
    application_incompatible: "Il pacchetto richiede un altro profilo o ABI di Revival.",
    amule_stop_required: "Arresta aMule prima di aggiornare o rimuovere il pacchetto.",
    media_stop_required: "Arresta Revival Media prima di aggiornare o rimuovere il pacchetto.",
    package_policy_invalid: "Il pacchetto contiene operazioni fuori dal profilo consentito.",
    package_format_invalid: "Il file non rispetta il formato dei pacchetti Revival.",
    package_signature_invalid: "Firma del pacchetto non valida.",
    package_digest_invalid: "Contenuto alterato o incompleto.",
    operation_in_progress: "Attendi la conclusione dell’altra operazione sui pacchetti.",
    state_space_insufficient: "Spazio insufficiente sulla partizione di stato.",
    trusted_verifier_unavailable: "Verificatore o chiave pubblica assente dalla root di sistema.",
    version_conflict: "Versione già presente o precedente al limite di aggiornamento.",
  };
  let verified;
  let busy = false;

  function request(action, body) {
    return window.revivalDashboard.request("/api/apps" + (action ? "?action=" + action : ""), body);
  }

  function controls() {
    for (const control of [...form.elements, reload, ...list.querySelectorAll("button")])
      control.disabled = busy || (control === install && !verified);
  }

  async function run(action, pending) {
    if (busy) return;
    busy = true;
    controls();
    message.textContent = pending;
    try {
      message.textContent = await action();
    } catch (error) {
      message.textContent = Object.hasOwn(packageErrors, error.message) ? packageErrors[error.message] : error.message;
    } finally {
      busy = false;
      controls();
    }
  }

  function clearPreview() {
    verified = undefined;
    preview.textContent = "";
    controls();
  }

  function workSummary(app) {
    if (!Object.hasOwn(app, "declared_work"))
      return "Priorità non dichiarata o non riportata dal NAS. Con lo schema 1 il servizio eredita la priorità di avvio.";
    const work = app.declared_work;
    const jobs = work?.workloads;
    const classes = new Map([["ordinary", "ordinario"], ["background", "in background"]]);
    // The NAS admits the profile and signed payload. Validate only the display fields.
    const identifier = name => typeof name === "string" && /^[a-z][a-z0-9-]{0,31}$/.test(name);
    if (!identifier(app.id) || !identifier(app.profile) ||
        !classes.has(work?.default) || Object.keys(work).length !== 2 ||
        !jobs || typeof jobs !== "object" || Array.isArray(jobs) ||
        Object.entries(jobs).some(([name, value]) => !identifier(name) || !classes.has(value) ||
          (work.default === "background" && value !== "background")) ||
        JSON.stringify(work).length > 4096)
      throw new Error("Dichiarazione di priorità non compatibile. Verifica il pacchetto.");
    return [`Richiesta di priorità firmata e ammessa dal NAS · servizio ${classes.get(work.default)}`,
      ...Object.keys(jobs).sort().map(name => `${name} ${classes.get(jobs[name])}`),
      "Effetto sui processi non verificato"].join(" · ");
  }

  async function refresh() {
    const data = await request();
    const installed = data.apps.filter(app => app.installed);
    list.replaceChildren(...installed.map(app => {
      const row = document.createElement("tr");
      row.insertCell().textContent = app.name;
      row.insertCell().textContent = app.version;
      const actions = row.insertCell();
      actions.className = "settings-toolbar";
      if ((app.id === "media" && document.body.dataset.mediaRuntime === "yes") || app.id === "amule") {
        const link = document.createElement("a");
        link.className = "button";
        link.href = app.id === "media" ? "#services/media" : "#services/torrents";
        link.textContent = app.id === "media" ? "Gestisci" : "Download Station";
        actions.append(link);
      }
      if (app.previous_version) {
        addAction(actions, app, "rollback", "Ripristina " + app.previous_version);
      }
      addAction(actions, app, "uninstall", "Rimuovi");
      return row;
    }));
    list.closest("table").hidden = !installed.length;
    empty.hidden = installed.length > 0;
    return "";
  }

  function addAction(target, app, action, label) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button";
    button.disabled = busy;
    button.textContent = label;
    button.addEventListener("click", () => {
      if (!window.confirm(label + " · " + app.name + "?")) return;
      run(async () => {
        await request(action, {id: app.id});
        await refresh();
        return action === "rollback" ? "Versione precedente ripristinata." : "Pacchetto rimosso. I dati sono conservati.";
      }, "Operazione in corso…");
    });
    target.append(button);
  }

  input.addEventListener("change", clearPreview);
  form.addEventListener("submit", event => {
    event.preventDefault();
    clearPreview();
    const file = input.files[0];
    if (!file || !file.size || file.size > 8 * 1024 * 1024) {
      message.textContent = "Seleziona un pacchetto di massimo 8 MiB.";
      return;
    }
    run(async () => {
      const {app} = await request("inspect", file);
      preview.textContent = [
        app.name + " " + app.version,
        app.current_version ? "Installata " + app.current_version : "",
        app.abi,
        ...(app.requires ?? []),
        workSummary(app),
      ].filter(Boolean).join(" · ");
      verified = file;
      return "Firma e compatibilità verificate.";
    }, "Verifica in corso…");
  });
  install.addEventListener("click", () => {
    if (!verified || !window.confirm("Installare il pacchetto verificato?")) return;
    run(async () => {
      const {app} = await request("install", verified);
      form.reset();
      clearPreview();
      await refresh();
      return app.name + " " + app.version + " installato.";
    }, "Installazione in corso…");
  });
  reload.addEventListener("click", () => run(refresh, "Caricamento…"));
  document.addEventListener("revival-view", event => {
    if (event.detail.administrator && event.detail.view === "apps") run(refresh, "Caricamento…");
  });
})();

// Dashboard module: apps
(() => {
  const form = document.querySelector("#system-update-upload");
  if (!form) return;
  const file = document.querySelector("#system-update-file");
  const message = document.querySelector("#system-update-status");
  const progress = document.querySelector("#system-update-progress");
  const arm = document.querySelector("#system-update-arm");
  const cancel = document.querySelector("#system-update-cancel");
  const images = document.querySelector("#system-update-images");
  const recheck = document.querySelector("#system-update-recheck");
  const services = document.querySelector("#system-update-services");
  const results = document.querySelector("#system-update-results");
  const release = document.querySelector("#apps-release");
  const rootMode = document.querySelector("#apps-root");
  const systemReload = document.querySelector("#apps-system-refresh");
  const systemMessage = document.querySelector("#apps-system-message");
  const labels = {
    empty: "Seleziona un aggiornamento di sistema firmato.",
    uploading: "Caricamento in corso. Puoi eliminare una preparazione interrotta.",
    verifying: "Verifica delle firme, delle immagini e della Transcend in corso.",
    ready: "Nuova root verificata. Conferma quando il NAS può fermare i servizi e riavviarsi in manutenzione.",
    armed: "Richiesta salvata. Arresto dei servizi e riavvio in manutenzione.",
    held: "Aggiornamento trattenuto in soccorso.",
    trial: "Nuova root avviata. Verifica dell’accesso amministrativo in corso.",
    installed: "Aggiornamento installato e riletto.",
    "rolled-back": "Versione precedente ripristinata e riletta.",
    verification_failed: "Verifica fallita. La root corrente è ancora in uso.",
    shutdown_failed: "Riavvio rifiutato, richiesta rimossa. Controlla lo stato del NAS, elimina la preparazione e ripeti la verifica.",
    shutdown_failed_armed: "Arresto incompleto. La richiesta è ancora salvata e può partire al prossimo riavvio.",
  };
  const errors = {
    state_space_insufficient: "Spazio insufficiente sulla partizione di stato. Libera spazio e ricontrolla i requisiti.",
    verified_state_unavailable: "Partizione di stato non verificata. Ripristina il montaggio e ricontrolla i requisiti.",
    state_unavailable: "Partizione di stato non accessibile. Controlla il montaggio e riprova.",
    update_not_verified: "Preparazione incompleta o modificata. Eliminala e verifica di nuovo il pacchetto.",
    update_busy: "Operazione in corso. Attendi e ricontrolla i requisiti.",
    update_present: "Elimina la preparazione precedente prima di caricare un nuovo aggiornamento.",
    upload_offset_conflict: "Il caricamento è stato interrotto. Elimina la preparazione e riprova.",
    maintenance_boot_unavailable: "L’ambiente di soccorso installato richiede l’abilitazione della manutenzione.",
    samba_state_incompatible: "La configurazione Samba è incompatibile con almeno una delle due immagini. Controlla i permessi delle cartelle prima di riavviare.",
    samba_legacy_paths_unavailable: "La versione selezionata o quella di ripristino richiede che tutte le cartelle pubblicate da Samba siano disponibili. Controlla i percorsi in Permessi per cartella.",
    samba_state_busy: "È in corso una modifica allo stato del NAS. Attendi che termini e riprova.",
    samba_state_unavailable: "Impossibile leggere i permessi Samba. Verifica le condivisioni e riprova.",
    update_state_formats_unavailable: "Ricarica il pacchetto per verificare la compatibilità delle due immagini con lo stato del NAS.",
  };
  let state;
  let active = false;
  let busy = false;
  let timer;
  let rebootDeadline;
  let reading;
  let serviceReading;
  let systemReading;
  let systemReadAt = -Infinity;
  let systemInvalidatedAt = -Infinity;
  let systemReadPending = false;
  let systemForceRead = false;

  function showSystemMessage(text) {
    systemMessage.textContent = text;
    systemMessage.hidden = !text;
  }

  function showSystem(sample, receivedAt) {
    const root = Array.isArray(sample.mounts) && sample.mounts.find(mount => mount?.name === "/");
    const mode = root?.readonly === true ? "Sola lettura" : root?.readonly === false ? "Lettura e scrittura" : "";
    release.textContent = typeof sample.release === "string" && sample.release.trim() ?
      "Revival OS " + sample.release.trim() : "Versione non rilevata";
    rootMode.textContent = mode ? mode + (root.journal_replay_disabled === true ? " · noload" : "") : "Stato non rilevato";
    systemReadAt = receivedAt;
    showSystemMessage("");
  }

  async function readSystem() {
    const dashboard = window.revivalDashboard;
    if (!active || !systemReadPending || systemReading || !dashboard.canRead()) return;
    systemReadPending = false;
    if (!systemForceRead) {
      const recent = dashboard.recentTelemetry();
      if (recent && recent.receivedAt > Math.max(systemReadAt, systemInvalidatedAt)) {
        showSystem(recent.data, recent.receivedAt);
        return;
      }
      if (systemReadAt >= systemInvalidatedAt && performance.now() - systemReadAt < 15_000) return;
    }
    const controller = new AbortController();
    systemReading = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]);
    systemReload.setAttribute("aria-disabled", "true");
    showSystemMessage("Rilettura del sistema in corso…");
    try {
      const sample = await dashboard.request("/api/telemetry", undefined, signal);
      signal.throwIfAborted();
      if (sample?.schema !== 1) throw new Error("Risposta di telemetria non valida");
      showSystem(sample, performance.now());
      systemForceRead = false;
    } catch (error) {
      if (error.status === 401) systemReadPending = false;
      if (!controller.signal.aborted || error.status === 401) {
        showSystemMessage(Number.isFinite(systemReadAt) ?
          "Rilettura non riuscita. Ultimi dati disponibili." : "Stato del sistema non disponibile. Riprova.");
        systemForceRead = false;
      }
    } finally {
      systemReading = undefined;
      systemReload.removeAttribute("aria-disabled");
      if (systemReadPending) readSystem();
    }
  }

  function suspendSystemRead() {
    if (!systemReading) return;
    systemReadPending = active;
    systemReading.abort();
    showSystemMessage("");
  }

  systemReload.addEventListener("click", () => {
    if (systemReading) return;
    systemReadPending = systemForceRead = true;
    readSystem();
  });

  function request(action, body, position) {
    return window.revivalDashboard.request("/api/system-update" + (action ? "?action=" + action : ""),
      body, undefined, position === undefined ? {} : {"X-Revival-Update": position});
  }

  function stopServiceRead() {
    serviceReading?.abort();
    results.hidden = true;
    results.replaceChildren();
  }

  // One bounded, serial snapshot. These observations never release the rescue latch.
  services.addEventListener("click", async () => {
    const dashboard = window.revivalDashboard;
    if (busy || serviceReading || !active || !dashboard.canRead() || services.hidden) return;
    const controller = serviceReading = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]);
    services.disabled = true;
    results.hidden = false;
    results.replaceChildren();
    function line(text) {
      const row = document.createElement("li");
      row.textContent = text;
      results.append(row);
    }
    function service(name, expected, running) {
      const condition = running === true ? "attivo" : running === false ? "non attivo" : "stato non disponibile";
      const policy = expected === true ? "avvio previsto" : expected === false ?
        "avvio automatico disabilitato" : "avvio da verificare";
      line(name + " · " + policy + " · " + condition);
    }
    async function read(path) {
      signal.throwIfAborted();
      try {
        return await dashboard.request(path, undefined, signal);
      } catch (error) {
        if (error.status === 401 || error.status === 403 || signal.aborted) throw error;
        return null;
      }
    }
    line("Controllo in corso…");
    try {
      const receipt = await read("/api/system-update");
      if (!receipt || receipt.token !== state.token || receipt.phase !== state.phase) {
        if (receipt) render(receipt);
        else results.firstChild.textContent = "Stato non disponibile. Riprova.";
        return;
      }
      const confirmed = {ssh: "SSH", dashboard: "pannello"}[receipt.confirmed_by];
      line("Pannello raggiungibile" + (confirmed ? " · avvio confermato via " + confirmed : ""));
      const sample = await read("/api/telemetry");
      const mounts = Array.isArray(sample?.mounts) ? sample.mounts : null;
      const volume = mounts?.find(item => item?.name === "/srv/revival/data");
      line("Volume dati · " + (!mounts ? "stato non disponibile" : !volume ? "non montato" :
        volume.readonly === true ? "sola lettura" : volume.readonly === false ? "lettura e scrittura" : "montato"));
      const remote = await read("/api/remote");
      service("SSH", remote?.ssh?.enabled, remote?.ssh?.active);
      if (remote?.sftp?.supported) service("SFTP amministrativo", remote.sftp.enabled, remote.sftp.active);
      for (const [id, name] of [["smb", "Samba"], ["nfs", "NFS"], ["rtorrent", "rTorrent"]]) {
        const expected = id === "smb" ? receipt.smb_autostart :
          (await read("/api/config?domain=" + id))?.effective?.autostart;
        const status = (await read("/api/admin?service=" + id))?.result;
        service(name, expected, status === "ok" ? true : status === "not-ready" ? false : null);
      }
      for (const [id, name] of [["media", "Revival Media"], ["amule", "aMule"]]) {
        if (id === "media" && document.body.dataset.mediaRuntime !== "yes") continue;
        const app = await read("/api/" + id + "?action=" + (id === "media" ? "status" : "summary"));
        if (app?.installed !== false) service(name, app?.enabled && app.autostart, app?.running);
      }
      results.firstChild.textContent = "Stato al momento della lettura. Ripeti il controllo se il volume si monta in ritardo.";
    } catch {
      if (!controller.signal.aborted && results.firstChild)
        results.firstChild.textContent = "Lettura interrotta. Riprova.";
    } finally {
      serviceReading = undefined;
      services.disabled = busy;
    }
  });

  function problemText(error) {
    return Object.hasOwn(errors, error.message) ? errors[error.message] : error.message;
  }

  function render(next) {
    const lastPhase = state?.phase;
    if (state?.token !== next.token || lastPhase !== next.phase) stopServiceRead();
    state = next;
    const {capable, phase, bytes, total} = state;
    if (lastPhase && lastPhase !== phase && ["installed", "rolled-back"].includes(phase)) {
      systemInvalidatedAt = performance.now();
      suspendSystemRead();
      systemReadPending = systemForceRead = true;
      readSystem();
    }
    if (phase === "armed" || phase === "trial") rebootDeadline ??= Date.now() + 180000;
    else rebootDeadline = undefined;
    form.hidden = !capable || phase !== "empty";
    progress.hidden = !capable || phase !== "uploading" || !total;
    if (total) {
      progress.max = total;
      progress.value = bytes;
    }
    const finished = ["installed", "rolled-back"].includes(phase);
    const blocked = !capable || Boolean(state.blocker);
    arm.hidden = blocked || phase !== "ready";
    recheck.hidden = capable && !["empty", "ready"].includes(phase);
    services.hidden = !finished;
    services.disabled = busy || Boolean(serviceReading);
    const pair = state.images;
    images.hidden = !pair;
    images.replaceChildren();
    if (pair) {
      const title = document.createElement("strong");
      title.textContent = "Kernel " + pair.kernel + " · Immagini di sistema (prefissi SHA-256)";
      images.append(title);
      for (const [label, value] of [["In uso", pair.current || "non verificata"],
        ["Candidata", pair.candidate], ["Ripristino", pair.rollback]]) {
        const item = document.createElement("span");
        const hash = document.createElement("code");
        hash.textContent = value;
        item.append(label + " ", hash);
        images.append(" ", item);
      }
    }
    cancel.hidden = !capable || ["empty", "verifying", "held", "armed", "trial", "shutdown_failed_armed"].includes(phase);
    cancel.textContent = ["installed", "rolled-back"].includes(phase) ?
      "Prepara un altro aggiornamento" : "Elimina la preparazione";
    for (const control of [...form.elements, arm, cancel]) control.disabled = busy;
    recheck.disabled = busy;
    if (blocked) for (const control of form.elements) control.disabled = true;
    message.textContent = capable ? labels[phase] ?? "" : errors.maintenance_boot_unavailable;
    if (blocked && ["empty", "ready"].includes(phase)) {
      message.textContent = errors[state.blocker] ?? errors.maintenance_boot_unavailable;
      if (["samba_state_incompatible", "samba_legacy_paths_unavailable", "samba_state_unavailable"].includes(state.blocker)
          && document.body.dataset.dashboardListener === "lan") {
        const link = document.createElement("a");
        link.href = "#share-permissions";
        link.textContent = "Permessi per cartella";
        message.append(" ", link);
      }
    }
    clearTimeout(timer);
    if (capable && active && window.revivalDashboard.canRead() &&
        (phase === "verifying" || Date.now() < rebootDeadline))
      timer = setTimeout(refresh, 2000);
  }

  async function refresh() {
    if (!active || busy || reading || !window.revivalDashboard.canRead()) return;
    clearTimeout(timer);
    const controller = new AbortController();
    reading = controller;
    try {
      const current = await window.revivalDashboard.request("/api/system-update", undefined, controller.signal);
      if (active && !busy && !controller.signal.aborted) render(current);
    } catch (error) {
      if (!active || busy || controller.signal.aborted || error.name === "AbortError") return;
      if (state?.phase === "armed" && [401, 403].includes(error.status)) {
        window.location.replace("/login.html");
      } else if (Date.now() < rebootDeadline && window.revivalDashboard.canRead()) {
        timer = setTimeout(refresh, 3000);
      } else {
        arm.hidden = form.hidden = cancel.hidden = services.hidden = true;
        images.hidden = true;
        stopServiceRead();
        recheck.hidden = false;
        message.textContent = state?.phase === "armed" ?
          "Il pannello è ancora irraggiungibile. Lo stato dell’aggiornamento è disponibile nel soccorso SSH." : problemText(error);
      }
    } finally {
      reading = undefined;
      if (controller.signal.aborted) refresh();
    }
  }

  function suspendRead() {
    clearTimeout(timer);
    reading?.abort();
    stopServiceRead();
  }

  async function run(action) {
    if (busy) return;
    busy = true;
    suspendRead();
    render(state);
    let problem;
    try {
      await action();
    } catch (error) {
      problem = problemText(error);
      if (state.phase === "ready") state.blocker = error.message;
    } finally {
      busy = false;
      render(state);
      if (problem) message.textContent = problem;
    }
  }

  recheck.addEventListener("click", refresh);
  form.addEventListener("submit", event => {
    event.preventDefault();
    const selected = file.files[0];
    if (!selected || !selected.size || selected.size > state.limit) {
      message.textContent = "Seleziona un file SWUpdate di massimo " + state.limit / 1048576 + " MiB.";
      return;
    }
    const required = Math.ceil(selected.size * 2 / 1024) + 16384;
    if (Number.isSafeInteger(state.available_kib) && required > state.available_kib) {
      message.textContent = errors.state_space_insufficient + " Servono " + Math.ceil(required / 1024) + " MiB.";
      return;
    }
    run(async () => {
      render(await request("begin", {size: selected.size}));
      const {token, chunk} = state;
      for (let offset = 0; offset < selected.size; offset += chunk) {
        const next = await request("chunk", selected.slice(offset, offset + chunk), token + ":" + offset);
        if (next.bytes !== Math.min(offset + chunk, selected.size))
          throw new Error("upload_offset_conflict");
        render(next);
      }
      render(await request("verify", {token}));
      form.reset();
    });
  });
  arm.addEventListener("click", () => {
    if (!arm.hidden && window.confirm("Fermare i servizi e riavviare il NAS per installare l’aggiornamento verificato?"))
      run(async () => render(await request("arm", {token: state.token})));
  });
  cancel.addEventListener("click", () => {
    if (window.confirm("Eliminare l’aggiornamento preparato?"))
      run(async () => render(await request("cancel", {})));
  });
  document.addEventListener("revival-view", event => {
    const next = event.detail.administrator === true && event.detail.view === "apps";
    if (!event.detail.administrator) {
      systemReadAt = systemInvalidatedAt = -Infinity;
      systemReadPending = systemForceRead = false;
      release.textContent = rootMode.textContent = "Da rilevare";
      showSystemMessage("");
    }
    if (next === active) return;
    active = next;
    if (active) {
      systemReadPending = true;
      readSystem();
      refresh();
    } else {
      suspendSystemRead();
      suspendRead();
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      suspendSystemRead();
      suspendRead();
    } else if (active) {
      readSystem();
      refresh();
    }
  });
  document.addEventListener("revival-session-paused", () => {
    suspendSystemRead();
    suspendRead();
  });
  document.addEventListener("revival-session-ready", () => {
    readSystem();
    refresh();
  });
})();
// Dashboard module: torrents
(() => {
  const engine = document.querySelector("#amule-download-engine");
  if (!engine || !window.revivalDashboard.hasNativeSession()) return;
  const stateLabel = document.querySelector("#amule-engine-status");
  const reasonLabel = document.querySelector("#amule-engine-reason");
  const message = document.querySelector("#amule-engine-message");
  const liveMessage = document.querySelector("#amule-engine-live-message");
  const open = document.querySelector("#amule-open");
  const buttons = Array.from(engine.querySelectorAll("[data-amule-action]"));
  const number = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 1});
  const numeric = value => typeof value === "number" && Number.isFinite(value) && value >= 0;
  const rate = value => !numeric(value) ? "n.d." : value < 1048576
    ? number.format(value / 1024) + " KiB/s" : number.format(value / 1048576) + " MiB/s";
  const enableService = "In Impostazioni aMule seleziona Abilita servizio, poi Salva e Applica.";
  const causes = {
    disabled: enableService,
    service_disabled: enableService,
    storage_protection_active: "La protezione del volume dati impedisce l’avvio di aMule.",
    raid_unavailable: "Volume RAID scrivibile non disponibile.",
    raid_path_invalid: "Le cartelle aMule sul RAID non sono disponibili.",
    thermal_unavailable: "Controllo termico in attesa di un campione valido.",
    network_unavailable: "Interfaccia di rete non disponibile.",
    port_conflict: "Una delle porte di aMule è già in uso.",
    service_busy: "Un comando per aMule è già in corso.",
    service_start_timeout: "aMule ha impiegato troppo tempo ad avviarsi.",
    service_stop_timeout: "aMule sta ancora terminando. Rileggi lo stato prima di riprovare.",
    service_start_failed: "Avvio di aMule non riuscito.",
    service_failed: "Il servizio aMule si è interrotto.",
    core_exited: "Il motore aMule si è arrestato in modo inatteso.",
    core_listener_unavailable: "Il motore aMule non ha aperto il collegamento locale.",
    api_unavailable: "Motore attivo. Interfaccia temporaneamente indisponibile.",
    api_listener_unavailable: "Il servizio web di aMule non è riuscito a inizializzarsi.",
    power_transition_in_progress: "Attendi la fine dell’operazione sul NAS.",
  };
  let visible = false;
  let busy = false;
  let stale = false;
  const unavailableMetrics = new Set();
  const metricSamples = new Map();
  const sampleTime = new Intl.DateTimeFormat("it-IT", {hour: "2-digit", minute: "2-digit"});
  const metricSources = {
    "/amule/api/v1/status": {
      interval: 20000,
      extract(data) {
        if (data.ec_connected === false) throw new Error("amule_ec_disconnected");
        return {download_bps: data.speeds?.download_speed_bytes_per_second,
          upload_bps: data.speeds?.upload_speed_bytes_per_second};
      },
    },
    "/amule/api/v1/downloads?limit=1": {
      interval: 60000,
      extract: data => ({downloads: data.total}),
    },
  };
  let state;
  let metrics = {};
  let reading;
  let readingMetrics;
  let timer;

  function showMessage(text) {
    message.textContent = text;
    message.hidden = !text;
  }

  function render() {
    const installed = state?.installed === true;
    engine.hidden = !installed && !stale;
    if (engine.hidden) return;
    const running = state?.running === true;
    const transition = state?.transition === true || state?.reason === "starting_or_stopping";
    stateLabel.textContent = stale ? running ? "Attivo (ultimo stato)"
      : installed ? "Stato non aggiornato" : "Stato non disponibile"
      : state?.reason === "stopping" ? "Arresto in corso" : transition ? "Operazione in corso" : running ? "Attivo" : "Fermo";
    stateLabel.classList.toggle("good", running && !stale && !transition);
    let reason = !stale && state?.reason === "stopping" && running
      ? "Il motore sta terminando le operazioni in corso." : "";
    if (!stale && !transition) {
      reason = causes[state.reason] || "";
      if (!running && state.last_error) {
        const previous = causes[state.last_error] || state.last_error;
        if (previous !== reason) {
          reason += (reason ? " " : "") + "Ultimo errore di aMule. " + previous;
        }
      }
    }
    reasonLabel.textContent = reason;
    reasonLabel.hidden = !reasonLabel.textContent;
    open.hidden = !running || state.api_ready === false || transition || stale;
    document.querySelector("#amule-engine-download").textContent = rate(metrics.download_bps);
    document.querySelector("#amule-engine-upload").textContent = rate(metrics.upload_bps);
    document.querySelector("#amule-engine-queue").textContent = numeric(metrics.downloads)
      ? number.format(metrics.downloads) : "n.d.";
    document.querySelector("#amule-engine-memory").textContent = numeric(state?.rss_kib)
      ? number.format(state.rss_kib / 1024) + " MiB" : "n.d.";
    let metricMessage = "";
    if (running && state.reason !== "stopping" && (state.api_ready === false || unavailableMetrics.size)) {
      const affected = state.api_ready === false ? metricSamples.keys() : unavailableMetrics;
      const previous = Array.from(affected, path => metricSamples.get(path)).filter(Boolean);
      metricMessage = previous.length
        ? "Statistiche in attesa di aggiornamento. Ultimi dati delle " + sampleTime.format(Math.min(...previous)) + "."
        : "Statistiche temporaneamente indisponibili.";
    }
    liveMessage.textContent = stale ? "Impossibile rileggere lo stato di aMule." : metricMessage;
    liveMessage.hidden = !liveMessage.textContent;
    for (const button of buttons) {
      button.disabled = busy || stale || transition || (button.dataset.amuleAction === "start"
        ? running || state.enabled === false ||
          ["raid_unavailable", "thermal_unavailable", "storage_protection_active"].includes(state.reason)
        : !running);
    }
  }

  const request = (action, body, signal) =>
    window.revivalDashboard.request("/api/amule?action=" + action, body, signal);

  const readSignal = (signal, timeout) => AbortSignal.any([signal, AbortSignal.timeout(timeout)]);

  async function readMetric(path, extract, signal) {
    try {
      const data = await window.revivalDashboard.request(path, undefined, readSignal(signal, 32000));
      const fields = extract(data);
      if (Object.values(fields).some(value => !numeric(value))) throw new Error("amule_metrics_invalid");
      if (signal.aborted) return;
      Object.assign(metrics, fields);
      metricSamples.set(path, Date.now());
      unavailableMetrics.delete(path);
    } catch {
      if (!signal.aborted) unavailableMetrics.add(path);
    }
    if (!signal.aborted) render();
  }

  function scheduleRead() {
    clearTimeout(timer);
    if (!visible || !window.revivalDashboard.canRead()) return;
    const transition = state?.transition || state?.reason === "starting_or_stopping";
    const recovering = state?.running && state?.api_ready === false;
    const delay = state?.reason === "stopping" ? 8000 : transition ? 1500 : stale || recovering ? 8000 : 20000;
    timer = setTimeout(refresh, delay);
  }

  function cancelMetrics() {
    readingMetrics?.abort();
    readingMetrics = undefined;
  }

  function resetMetrics() {
    cancelMetrics();
    metrics = {};
    metricSamples.clear();
    unavailableMetrics.clear();
  }

  async function refreshMetrics(force) {
    if (readingMetrics) return;
    const now = Date.now();
    const due = Object.entries(metricSources).filter(([path, source]) =>
      force || unavailableMetrics.has(path) || now - (metricSamples.get(path) || 0) >= source.interval);
    if (!due.length) return;
    const current = new AbortController();
    readingMetrics = current;
    try {
      await Promise.all(due.map(([path, source]) => readMetric(path, source.extract, current.signal)));
    } finally {
      if (readingMetrics === current) readingMetrics = undefined;
    }
  }

  function cancelRead() {
    reading?.abort();
    reading = undefined;
    cancelMetrics();
  }

  async function refresh(forceMetrics = false) {
    if (!visible || !window.revivalDashboard.canRead() || reading || busy) return;
    clearTimeout(timer);
    const current = new AbortController();
    reading = current;
    const {signal} = current;
    try {
      const next = await request("summary", undefined, readSignal(signal, 7000));
      if (signal.aborted) return;
      if (typeof next.installed !== "boolean" || (next.installed && typeof next.running !== "boolean")) {
        throw new Error("amule_status_invalid");
      }
      if (!next.running || state?.generation !== next.generation) resetMetrics();
      state = next;
      stale = false;
      const live = next.running && !next.transition && next.reason !== "starting_or_stopping" &&
        next.api_ready !== false;
      if (!live) cancelMetrics();
      render();
      if (live) refreshMetrics(forceMetrics);
    } catch (error) {
      if (signal.aborted) return;
      cancelMetrics();
      if (error.status === 404) {
        state = undefined;
        stale = false;
        resetMetrics();
      } else {
        stale = true;
      }
      render();
    } finally {
      if (reading === current) {
        reading = undefined;
        scheduleRead();
      }
    }
  }

  for (const button of buttons) {
    button.addEventListener("click", async () => {
      if (!visible || busy || button.disabled) return;
      cancelRead();
      busy = true;
      render();
      showMessage("Operazione in corso…");
      try {
        const reply = await request(button.dataset.amuleAction, {}, AbortSignal.timeout(20_000));
        if (reply.accepted) state = {...state, transition: true, last_error: null};
        showMessage("");
      } catch (error) {
        showMessage(error.name === "TimeoutError" ? "Risposta tardiva. Rileggi lo stato prima di riprovare."
          : causes[error.message] || error.message);
      } finally {
        busy = false;
        render();
        await refresh();
      }
    });
  }

  document.querySelector("#torrents-reload").addEventListener("click", () => refresh(true));
  document.addEventListener("revival-view", ({detail}) => {
    const next = detail.view === "torrents" && detail.administrator === true;
    if (next === visible) return;
    visible = next;
    if (visible) refresh();
    else {
      clearTimeout(timer);
      cancelRead();
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      clearTimeout(timer);
      cancelRead();
    } else refresh();
  });
  document.addEventListener("revival-session-paused", () => {
    clearTimeout(timer);
    cancelRead();
  });
  document.addEventListener("revival-session-ready", () => refresh());
})();

// Dashboard module: media
(() => {
  const page = document.querySelector("#media");
  if (!page) return;
  const find = id => document.querySelector("#media-" + id);
  const buttons = Array.from(page.querySelectorAll("[data-media-action]"));
  const reload = find("reload");
  const diagnostics = find("diagnostics");
  const loadLog = find("load-log");
  const playback = find("playback");
  const videoSupport = document.createElement("video");
  const catalogPrev = find("catalog-prev");
  const catalogNext = find("catalog-next");
  const number = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 1});
  const integer = value => Number.isSafeInteger(value) && value >= 0;
  const amount = value => integer(value) ? number.format(value) : "n.d.";
  const date = epoch => integer(epoch) && epoch > 0 && epoch < 8640000000000
    ? new Date(epoch * 1000).toLocaleString("it-IT", {dateStyle: "medium", timeStyle: "short"}) : "—";

  const reasons = {
    disabled: "Abilita il servizio dalle impostazioni di Revival Media.",
    not_configured: "Imposta il volume e almeno una cartella prima di avviare il servizio.",
    storage_unavailable: "Volume o cartelle pubblicate non disponibili.",
    storage_not_ready: "Volume o cartelle pubblicate non disponibili.",
    network_unavailable: "Interfaccia LAN autorizzata non disponibile.",
    starting_or_stopping: "Operazione sul servizio in corso.",
    start_failed: "Avvio non riuscito. Consulta il log del servizio.",
    media_start_failed: "Avvio non riuscito. Consulta il log del servizio.",
    media_busy: "Un’altra operazione sul servizio è in corso.",
    media_storage_busy: "Lo storage è occupato da un’operazione amministrativa.",
    media_lan_unavailable: "L’interfaccia scelta non è sulla rete autorizzata.",
    media_volume_unavailable: "Il percorso configurato non corrisponde a un volume montato. Controlla il punto di montaggio in Impostazioni.",
    media_directory_excluded: "Una cartella selezionata è riservata ai download.",
    media_disabled_or_not_installed: "Installa e abilita Revival Media prima di avviarlo.",
    "catalog-space": "Spazio insufficiente per aggiornare il catalogo.",
    "index-failed": "Indicizzazione non riuscita. Consulta il log del servizio.",
    "service-stopped": "L'indicizzazione attende il riavvio del servizio.",
    "raid-busy": "Indicizzazione rinviata durante la sincronizzazione RAID.",
    "raid-degraded": "Indicizzazione rinviata perché il RAID è degradato.",
    "power-unknown": "Indicizzazione in attesa di uno stato energetico recente.",
    "maintenance-unavailable": "Scheduler di manutenzione non disponibile.",
    "mount-unavailable": "Volume multimediale non disponibile.",
    "unsupported-mount": "Il filesystem montato non è supportato dal servizio.",
    memory: "Indicizzazione rinviata per memoria disponibile insufficiente.",
    load: "Indicizzazione rinviata per il carico del sistema.",
    standby: "Indicizzazione rinviata durante lo standby dei dischi.",
    disks_standby: "Indicizzazione rinviata durante lo standby dei dischi.",
    maintenance: "Indicizzazione rinviata durante la manutenzione.",
    io_busy: "Indicizzazione rinviata per il carico dei dischi.",
    memory_pressure: "Indicizzazione rinviata per memoria disponibile insufficiente.",
    streaming: "Indicizzazione rinviata durante la riproduzione.",
    media_stop_required: "Arresta il servizio prima di modificare il pacchetto.",
  };
  const labels = {
    idle: "In attesa", requested: "Richiesta", queued: "In coda", running: "In corso", scanning: "In corso",
    deferred: "Rinviata", complete: "Completata", failed: "Errore", disabled: "Disattivata",
  };
  let visible = false;
  let busy = false;
  let unavailable = false;
  let state;
  let reading;
  let logReading;
  let catalogReading;
  let catalogPage = 0;
  let catalogCursors = [0];
  let catalogNextCursor = null;
  let timer;
  let previousCpu;

  function write(id, value) {
    find(id).textContent = value;
  }

  function note(id, text) {
    write(id, text);
    find(id).hidden = !text;
  }

  const request = (action, body, signal) =>
    window.revivalDashboard.request("/api/media?action=" + action, body, signal);

  function renderControls() {
    const running = state?.running === true;
    const transition = state?.reason === "starting_or_stopping";
    page.setAttribute("aria-busy", String(busy));
    reload.disabled = busy || Boolean(reading);
    loadLog.disabled = Boolean(logReading);
    catalogPrev.disabled = Boolean(catalogReading) || catalogPage === 0;
    catalogNext.disabled = Boolean(catalogReading) || catalogNextCursor === null;
    for (const button of buttons) {
      const action = button.dataset.mediaAction;
      button.disabled = busy || unavailable || transition || (action === "start"
        ? running || state?.enabled !== true ||
          ["not_configured", "storage_unavailable", "storage_not_ready", "network_unavailable", "media_volume_unavailable"].includes(state?.reason)
        : !running || (action === "index" && ["running", "scanning", "queued", "requested"].includes(state.index_state)));
    }
  }

  function render(next) {
    const installed = next.installed === true;
    find("service").hidden = !installed;
    find("uninstalled").hidden = installed;
    const running = next.running === true;
    playback.hidden = !installed || !running;
    if (playback.hidden) playback.open = false;
    if (!installed) return;
    write("status", running ? "Attivo" : next.reason === "starting_or_stopping" ? "In transizione" : "Fermo");
    find("status").classList.toggle("good", running);
    note("reason", reasons[next.reason] || (next.reason === "failed" ? "Controlla il log del servizio." : ""));
    write("version", typeof next.version === "string" ? next.version : "n.d.");
    write("port", amount(next.port));
    write("streams", amount(next.active_streams));
    write("memory", integer(next.rss_kib) ? number.format(next.rss_kib / 1024) + " MiB" : "n.d.");
    const now = performance.now();
    const cpu = running && integer(next.cpu_ticks) && integer(next.cpu_hz) && next.cpu_hz > 0;
    const percentage = cpu && previousCpu && next.cpu_ticks >= previousCpu.ticks && now > previousCpu.time
      ? 100000 * (next.cpu_ticks - previousCpu.ticks) / (next.cpu_hz * (now - previousCpu.time)) : null;
    write("cpu", percentage === null ? "n.d." : number.format(percentage) + "%");
    previousCpu = cpu ? {ticks: next.cpu_ticks, time: now} : null;
    const counts = ["video", "audio", "photos"].map(key => next.indexed?.[key]);
    const indexed = counts.every(integer) ? counts.reduce((sum, value) => sum + value, 0) : next.indexed;
    const complete = running && next.index_state === "idle" && !next.defer_reason && integer(next.last_index) && next.last_index > 0;
    write("indexed", amount(indexed));
    const indexState = next.defer_reason === "index-failed" ? "Errore"
      : next.defer_reason && next.index_state === "idle" ? "Rinviata"
      : complete ? labels.complete : labels[next.index_state];
    write("index-state", indexState ?? "n.d.");
    write("last-index", date(next.last_index));
    write("next-index", date(next.next_index));
    note("defer-reason", reasons[next.defer_reason] || (next.defer_reason ? "Indicizzazione rinviata. Consulta il log."
      : complete && indexed === 0 ? "Nessun contenuto indicizzato. Verifica che Revival Media possa leggere i file pubblicati e che il loro formato sia supportato." : ""));
    const directories = Array.isArray(next.directories) ? next.directories
      : typeof next.directory === "string" ? next.directory.split(",") : [];
    find("directory-list").replaceChildren(...directories.filter(value => typeof value === "string" && value).slice(0, 8)
      .map(value => {
        const node = document.createElement("li");
        node.textContent = value;
        return node;
      }));
    find("directories").hidden = !find("directory-list").childElementCount;
  }

  function schedule() {
    clearTimeout(timer);
    if (visible && window.revivalDashboard.canRead() && state?.installed) timer = setTimeout(refresh, 20000);
  }

  async function refresh() {
    clearTimeout(timer);
    if (!visible || !window.revivalDashboard.canRead() || reading || busy) return;
    reading = new AbortController();
    renderControls();
    try {
      const {signal} = reading;
      const next = await request("status", undefined, signal);
      if (typeof next.installed !== "boolean") throw new Error("Stato di Revival Media non valido.");
      if (!signal.aborted) {
        const indexChanged = state?.last_index !== next.last_index;
        state = next;
        if (unavailable) note("message", "");
        unavailable = false;
        render(state);
        if (indexChanged && playback.open) {
          catalogReading?.abort();
          readCatalog(0, 0);
        }
      }
    } catch (error) {
      if (error.name !== "AbortError") {
        unavailable = true;
        note("message", "Lo stato di Revival Media non è disponibile.");
      }
    } finally {
      const stale = reading.signal.aborted;
      reading = undefined;
      renderControls();
      if (stale && visible && window.revivalDashboard.canRead() && !busy) refresh();
      else schedule();
    }
  }

  for (const button of buttons) {
    button.addEventListener("click", async () => {
      if (!visible || busy || button.disabled) return;
      clearTimeout(timer);
      reading?.abort();
      busy = true;
      renderControls();
      note("message", "Operazione in corso…");
      const action = button.dataset.mediaAction;
      try {
        await request(action, {});
        if (action !== "index") previousCpu = null;
        note("message", action === "index" ? "Richiesta di indicizzazione inviata." : "");
      } catch (error) {
        note("message", reasons[error.message] || error.message);
      } finally {
        busy = false;
        renderControls();
        await refresh();
      }
    });
  }

  async function readLog() {
    if (!visible || !window.revivalDashboard.canRead() || !diagnostics.open || logReading) return;
    logReading = new AbortController();
    renderControls();
    write("log", "Caricamento…");
    try {
      const {signal} = logReading;
      const result = await request("log", undefined, signal);
      if (!signal.aborted) write("log", typeof result.log === "string" && result.log ? result.log : "Nessun evento.");
    } catch (error) {
      if (error.name !== "AbortError") write("log", "Log del servizio non disponibile.");
    } finally {
      logReading = undefined;
      renderControls();
    }
  }

  async function readCatalog(pageNumber = 0, after = 0) {
    if (!visible || !window.revivalDashboard.canRead() || !playback.open || !state?.running) return;
    catalogReading?.abort();
    const reading = new AbortController();
    catalogReading = reading;
    renderControls();
    note("catalog-message", "Caricamento…");
    try {
      const {signal} = reading;
      const result = await request("catalog" + (after ? "&after=" + after : ""), undefined, signal);
      if (signal.aborted) return;
      const {address, port, items, next} = result;
      if (typeof address !== "string" || !/^\d{1,3}(\.\d{1,3}){3}$/.test(address) ||
          address.split(".").some(part => Number(part) > 255) ||
          !integer(port) || port < 1024 || port > 65535 ||
          !Array.isArray(items) || items.length > 24 ||
          (next !== null && (!integer(next) || next <= after)))
        throw new Error("Catalogo non valido");
      const rows = [];
      for (const item of items) {
        if (!item || !integer(item.id) || item.id <= after || typeof item.name !== "string" ||
            typeof item.mime !== "string" || !/^video\/[a-z0-9.+-]+$/i.test(item.mime)) continue;
        const suffix = item.mime === "video/mp4" ? ".mp4" : "";
        const url = "http://" + address + ":" + port + "/MediaItems/" + item.id + suffix;
        const row = document.createElement("li");
        const title = document.createElement("span");
        title.textContent = item.name;
        const browser = videoSupport.canPlayType(item.mime);
        const action = document.createElement(browser ? "a" : "button");
        if (browser) {
          action.className = "button media-play";
          action.href = url;
          action.target = "_blank";
          action.rel = "noopener noreferrer";
          action.textContent = "Riproduci nel browser";
        } else {
          action.className = "button media-copy";
          action.type = "button";
          action.textContent = "Copia link HTTP";
          action.addEventListener("click", async () => {
            try {
              await navigator.clipboard.writeText(url);
              note("catalog-message", "Link HTTP copiato. Aprilo nel player dalla LAN autorizzata.");
            } catch {
              note("catalog-message", "Copia questo link nel player. " + url);
            }
          });
        }
        action.setAttribute("aria-label", action.textContent + " · " + item.name);
        row.append(title, action);
        rows.push(row);
      }
      find("videos").replaceChildren(...rows);
      catalogPage = pageNumber;
      catalogCursors = catalogCursors.slice(0, pageNumber);
      catalogCursors.push(after);
      catalogNextCursor = next;
      find("catalog-pages").hidden = !catalogPage && next === null;
      note("catalog-message", rows.length ? "" : "Nessun video indicizzato in questa pagina.");
    } catch (error) {
      if (catalogReading === reading)
        note("catalog-message", error.name === "AbortError" ? "" : "I video del catalogo non sono disponibili.");
    } finally {
      if (catalogReading === reading) catalogReading = undefined;
      renderControls();
    }
  }

  reload.addEventListener("click", () => {
    refresh();
    if (playback.open) readCatalog();
  });
  playback.addEventListener("toggle", () => {
    if (playback.open) readCatalog();
    else {
      catalogReading?.abort();
      find("videos").replaceChildren();
      find("catalog-pages").hidden = true;
      note("catalog-message", "");
    }
  });
  catalogPrev.addEventListener("click", () => readCatalog(catalogPage - 1, catalogCursors[catalogPage - 1]));
  catalogNext.addEventListener("click", () => readCatalog(catalogPage + 1, catalogNextCursor));
  loadLog.addEventListener("click", readLog);
  diagnostics.addEventListener("toggle", () => {
    if (diagnostics.open) readLog();
    else logReading?.abort();
  });
  document.addEventListener("revival-view", ({detail}) => {
    const next = detail.view === "media" && detail.administrator === true;
    if (next === visible) return;
    visible = next;
    if (visible) refresh();
    else {
      clearTimeout(timer);
      reading?.abort();
      logReading?.abort();
      playback.open = false;
      catalogReading?.abort();
      diagnostics.open = false;
      write("log", "");
      previousCpu = null;
      note("message", "");
    }
  });
  function suspendReads() {
    clearTimeout(timer);
    reading?.abort();
    logReading?.abort();
    catalogReading?.abort();
    previousCpu = null;
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) suspendReads();
    else refresh();
  });
  document.addEventListener("revival-session-paused", suspendReads);
  document.addEventListener("revival-session-ready", refresh);
})();
