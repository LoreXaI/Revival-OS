"use strict";

(() => {
  const view = document.querySelector("#share-permissions");
  if (!view) return;
  const find = id => view.querySelector("#share-permissions-" + id);
  const endpoint = "/api/share-permissions";
  const editor = find("editor");
  const form = find("form");
  const status = find("status");
  const report = find("editor-status");
  const rows = find("shares");
  const groupFields = find("groups");
  const nameInput = find("name");
  const directoryInput = find("directory");
  const encryption = find("encryption");
  const primary = find("primary");
  const groupPrimary = find("primary-by-group");
  const browse = find("browse");
  if (window.revivalDashboard.hasNativeSession?.() === false) browse.hidden = true;
  const folderBrowser = find("folder-browser");
  const add = find("add");
  const cancel = find("cancel");
  const save = find("save");
  const reload = find("reload");
  const pathInput = find("path");
  const modes = new Map([["read-only", "Sola lettura"], ["read-write", "Lettura e scrittura"]]);
  const permissions = new Map([
    ["", "Nessun accesso diretto"],
    ["read", "Sola lettura"],
    ["write", "Lettura e scrittura"],
  ]);
  const encryptionLabels = new Map([["required", "Obbligatoria"], ["if_required", "Su richiesta"]]);
  const errors = {
    invalid_share_policy: "Verifica il nome, la cartella, i permessi e la modalità di cifratura.",
    native_publication_unavailable: "Le identità Linux non sono disponibili.",
    samba_shares_revision_conflict: "La configurazione Samba è cambiata.",
    samba_share_groups_changed: "L’elenco dei gruppi Linux è cambiato.",
    samba_share_directories_unavailable: "Una cartella della configurazione non è più disponibile.",
    samba_shares_unavailable: "La configurazione delle condivisioni non è disponibile.",
    samba_restart_unavailable: "Samba non può riavviarsi. Verifica lo stato del volume e del servizio, poi riprova.",
    samba_share_change_reverted: "Il NAS ha ripristinato la configurazione precedente.",
    samba_share_rollback_unconfirmed: "Il ripristino della configurazione precedente non è confermato.",
    system_update_in_progress: "Attendi la conclusione dell’aggiornamento prima di salvare i permessi.",
    storage_busy: "Il volume dati è occupato da un’altra operazione. Riapri Sfoglia tra poco.",
    volume_unavailable: "Volume dati temporaneamente indisponibile. Riapri Sfoglia tra poco.",
  };
  let state;
  let individual;
  let memberRights;
  let operation;
  let loading;
  let saving = false;
  let needsReload = false;
  let active = false;
  let folder;
  let browsing;
  let failedFolder;

  function node(tag, label, cssClass) {
    const item = document.createElement(tag);
    if (label !== undefined) item.textContent = label;
    if (cssClass) item.className = cssClass;
    return item;
  }

  function option(value, label) {
    const item = node("option", label);
    item.value = value;
    return item;
  }

  function notice(target, label, error = false) {
    target.textContent = label;
    target.classList.toggle("settings-notice", error);
  }

  function validGroup(group) {
    return typeof group?.name === "string" && Number.isSafeInteger(group.gid) && group.gid > 0;
  }

  function validRules(groups) {
    return Array.isArray(groups) && groups.every(group => validGroup(group) && ["read", "write"].includes(group.permission));
  }

  function validDirectory(path) {
    return new TextEncoder().encode(path).length <= 255 && path.split("/").every(part =>
      /^[a-z0-9 ._'()\-\u0080-\u{10ffff}]+$/iu.test(part) && !part.startsWith(" ") && !part.endsWith(" ") &&
      part !== "." && part !== "..");
  }

  function snapshot(data) {
    if (!/^[a-f0-9]{64}$/.test(data?.revision) || typeof data.legacy?.name !== "string" ||
        typeof data.legacy?.directory !== "string" || typeof data.writable !== "boolean" ||
        !encryptionLabels.has(data.legacy.encryption ?? "required") ||
        !Array.isArray(data.groups) || !data.groups.every(validGroup) ||
        (data.primary_groups !== null && !validRules(data.primary_groups)) ||
        !Array.isArray(data.shares) || !data.shares.every(share =>
          typeof share?.name === "string" && typeof share.directory === "string" && validRules(share.groups) &&
          encryptionLabels.has(share.encryption ?? "required"))) {
      throw new Error("Risposta dei permessi Samba non valida.");
    }
    return data;
  }

  function rowButton(label, share, position, remove = false) {
    const button = node("button", label, remove ? "button danger" : "button");
    button.type = "button";
    button.dataset.shareEdit = remove ? "remove" : "edit";
    button.setAttribute("aria-label", label + " " + share.name);
    button.setAttribute("aria-haspopup", "dialog");
    button.addEventListener("click", () => openEditor(position, remove, button));
    return button;
  }

  function render() {
    const present = Boolean(state);
    const hasShares = Boolean(state?.shares.length);
    find("workspace").hidden = !present;
    const mainRules = present && (state.primary_groups === null ? "Accesso individuale" :
      state.primary_groups.map(group => `${group.name} · ${permissions.get(group.permission)}`).join(", ") || "Solo proprietario");
    find("legacy").textContent = present
      ? `${state.legacy.name} · ${state.legacy.directory === "." ? "Intero volume" : state.legacy.directory} · ${mainRules} · Cifratura ${encryptionLabels.get(state.legacy.encryption ?? "required").toLowerCase()}` : "";
    primary.setAttribute("aria-label", present ? `Modifica condivisione principale ${state.legacy.name}` : "Modifica condivisione principale");
    find("overlap").hidden = !present || state.primary_groups !== null;
    const warning = find("read-only");
    warning.hidden = state?.writable !== false;
    warning.textContent = state?.mount === "read-only" ? "Il volume è in sola lettura." :
      "La disponibilità del volume in scrittura non è confermata.";
    find("paths").replaceChildren();
    if (present) {
      for (const share of [state.legacy, ...state.shares])
        find("paths").append(option(share.directory, share.name));
    }
    renderPublications();
    find("empty").hidden = !present || hasShares;
    find("table").hidden = !hasShares;
    rows.replaceChildren();
    if (hasShares) {
      state.shares.forEach((share, position) => {
        const row = node("tr");
        row.setAttribute("role", "row");
        const name = node("th", share.name);
        name.scope = "row";
        name.setAttribute("role", "rowheader");
        const summary = share.groups.map(group => `${group.name} · ${permissions.get(group.permission)}`).join(", ");
        const actions = node("div", undefined, "settings-toolbar");
        actions.append(rowButton("Modifica", share, position), rowButton("Rimuovi", share, position, true));
        const actionCell = node("td");
        actionCell.append(actions);
        const directory = node("td", share.directory);
        directory.dataset.label = "Cartella";
        const permission = node("td", summary || "Solo proprietario");
        permission.dataset.label = "Permessi";
        const protection = node("td", encryptionLabels.get(share.encryption ?? "required"));
        protection.dataset.label = "Cifratura";
        for (const cell of [directory, permission, protection, actionCell]) cell.setAttribute("role", "cell");
        row.append(name, directory, permission, protection, actionCell);
        rows.append(row);
      });
    }
    updateControls();
  }

  function updateControls() {
    const unavailable = !state || Boolean(loading) || saving || needsReload;
    add.disabled = unavailable;
    primary.disabled = unavailable;
    find("group-fields").disabled = Boolean(operation?.remove || (operation?.primary && !groupPrimary.checked));
    updateInheritedGrants();
    updateImpact();
    reload.disabled = Boolean(loading) || saving || editor.open;
    rows.querySelectorAll("button").forEach(button => {
      button.disabled = unavailable;
    });
    cancel.disabled = saving;
    find("encryption-help").hidden = encryption.value !== "if_required";
    find("primary-help").hidden = groupPrimary.checked;
    find("primary-group-help").hidden = !groupPrimary.checked;
    groupPrimary.setAttribute("aria-describedby", groupPrimary.checked ? "share-permissions-primary-group-help" : "share-permissions-primary-help");
    save.disabled = unavailable || (operation?.primary ? !primaryModified() :
      !operation?.remove && !form.checkValidity());
    form.setAttribute("aria-busy", String(saving));
  }

  function primaryModified() {
    if (encryption.value !== (state.legacy.encryption ?? "required")) return true;
    if (groupPrimary.checked !== (state.primary_groups !== null)) return true;
    if (!groupPrimary.checked) return false;
    const saved = new Map(state.primary_groups.map(group => [group.gid, group.permission]));
    return Array.from(groupFields.querySelectorAll("select"))
      .some(control => control.value !== (saved.get(Number(control.dataset.gid)) ?? ""));
  }

  function covers(path, directory) {
    return directory && (path === "." || directory === path || directory.startsWith(path + "/"));
  }

  function configuredGrants(share) {
    const groups = share.groups !== null;
    let rules = share.groups;
    if (!groups) {
      if (!individual?.revision || individual.revision !== state.access_revision ||
          individual.share !== share.name || !Array.isArray(individual.users))
        return "Accessi individuali sconosciuti";
      rules = individual.users.filter(user => ["read", "write"].includes(user.permission));
    }
    if (!rules.length) return "Solo proprietario";
    return (groups ? "Gruppi" : "Utenti") + " · " + rules.map(rule => {
      const missing = groups && !state.groups.some(group => group.gid === rule.gid && group.name === rule.name);
      const note = missing ? " · gruppo non disponibile" : rule.syncing ? " · in sincronizzazione" : "";
      return `${rule.name} (${permissions.get(rule.permission)}${note})`;
    }).join(", ");
  }

  function nfsExport() {
    const nfs = state.nfs;
    if (nfs?.active === "stopped") return "NFS fermo";
    const mode = modes.get(nfs?.active);
    const client = nfs?.active === "read-only" ? nfs.read_client : nfs?.write_client;
    return mode && client && nfs.active === state.mount ?
      `Export NFS verificato · ${client} · ${mode}` : "Stato dell’export NFS sconosciuto";
  }

  function renderPublications() {
    const panel = find("publications");
    panel.replaceChildren();
    if (!active || !state) return;
    const directory = pathInput.value || ".";
    if (directory !== "." && !validDirectory(directory)) {
      panel.append(node("p", "Inserisci un percorso relativo valido.", "field-hint"));
      return;
    }
    const mount = state.mount === "unmounted" ? "Smontato" : modes.get(state.mount) ?? "Stato sconosciuto";
    const samba = state.samba === "stopped" ? "Fermo" : modes.get(state.samba) ?? "Stato sconosciuto";
    panel.append(node("p", `Volume dati · ${mount}`), node("p", `Servizio SMB · ${samba}`));
    const shares = [{...state.legacy, groups: state.primary_groups}, ...state.shares];
    const list = node("ul");
    for (const share of shares) {
      if (!covers(share.directory, directory)) continue;
      const via = share.directory === directory ? "Diretta" :
        "Tramite " + (share.directory === "." ? "la radice del volume" : share.directory);
      const protection = encryptionLabels.get(share.encryption ?? "required").toLowerCase();
      const item = node("li");
      item.append(node("strong", `${share.name} · ${via}`), node("div", configuredGrants(share)),
        node("small", `Cifratura ${protection}`, "field-hint"));
      list.append(item);
    }
    panel.append(list.children.length ? list : node("p", "Nessuna condivisione SMB configurata per questa cartella."));
    const client = value => value === "" ? "Nessuno" : value ?? "Sconosciuto";
    panel.append(node("p", "NFS · Client configurati per l’intero volume"),
      node("p", `Sola lettura · ${client(state.nfs?.read_client)}`),
      node("p", `Lettura e scrittura · ${client(state.nfs?.write_client)}`),
      node("p", nfsExport()),
      node("p", "L’accesso NFS vale per il computer autorizzato, indipendentemente dagli utenti e dai gruppi SMB. Ricarica per aggiornare i dati.", "field-hint"));
  }

  function updateImpact() {
    if (!active || !state || !operation || !editor.open) return;
    const {primary: main, index, remove} = operation;
    const old = main ? {...state.legacy, groups: state.primary_groups} : state.shares[index];
    const rules = remove || (main && !groupPrimary.checked) ? [] : changedGroups();
    const revoked = old?.groups?.filter(rule => {
      const next = rules.find(group => group.gid === rule.gid && group.name === rule.name);
      return !next || (rule.permission === "write" && next.permission === "read");
    });
    const notes = [];
    if (main && old.groups === null && groupPrimary.checked)
      notes.push("Le regole individuali saranno sostituite da quelle di gruppo.");
    if (old && !main && !remove && old.directory !== directoryInput.value)
      notes.push(`La condivisione non punterà più a ${old.directory}.`);
    if (revoked?.length)
      notes.push("Permessi diretti ridotti o rimossi per " + revoked.map(group => group.name).join(", ") + ".");
    if (old && (remove || revoked?.length || (!main && old.directory !== directoryInput.value))) {
      const others = state.shares.filter((share, position) => position !== index);
      if (!main) others.push(state.legacy);
      const paths = others.filter(share => covers(share.directory, old.directory)).map(share => share.name);
      if (paths.length) notes.push("Altre condivisioni della stessa cartella o di cartelle superiori · " + paths.join(", ") + ".");
      notes.push("Le regole NFS restano invariate.");
    }
    if (modes.has(state.samba))
      notes.push("Una modifica alle regole riavvia Samba se ancora attivo.");
    else if (state.samba === "stopped")
      notes.push("Samba è fermo. Salvare le regole non lo avvia.");
    else notes.push("L’applicazione può interrompere le connessioni SMB.");
    notes.push(nfsExport() + ".");
    find("impact").textContent = notes.join(" ");
  }

  function updateInheritedGrants() {
    const warning = find("encryption-overlap");
    if (!state || !operation || operation.remove) {
      warning.hidden = true;
      return;
    }
    const directory = operation.primary ? state.legacy.directory : directoryInput.value;
    const parents = state.shares.filter((share, index) => index !== operation.index);
    if (!operation.primary) parents.push({...state.legacy, groups: state.primary_groups ?? []});
    const sources = parents.filter(share => covers(share.directory, directory));
    const unencrypted = sources.filter(share => share.encryption === "if_required");
    warning.hidden = encryption.value !== "required" || !unencrypted.length;
    warning.textContent = warning.hidden ? "" : `Chi ha accesso anche da ${unencrypted.map(share => share.name).join(", ")} può raggiungere questa cartella senza cifratura.`;
    if (operation.primary) return;
    for (const note of groupFields.querySelectorAll("[data-inherited-gid]")) {
      const grants = sources.flatMap(share => {
        const group = share.groups.find(item => item.gid === Number(note.dataset.inheritedGid) &&
          item.name === note.dataset.groupName);
        return group ? [`${share.name} (${permissions.get(group.permission)})`] : [];
      });
      note.textContent = grants.length ? "Accesso disponibile anche da " + grants.join(", ") + "." : "";
      note.hidden = !grants.length;
    }
  }

  async function load() {
    loading?.abort();
    const request = new AbortController();
    loading = request;
    updateControls();
    notice(status, "Lettura delle condivisioni…");
    const get = path => window.revivalDashboard.request(path, undefined, request.signal);
    try {
      const eligibility = Promise.allSettled([get("/api/accounts"), get("/api/access")]);
      const data = await get(endpoint);
      if (loading !== request) return;
      state = snapshot(data);
      const [accounts, access] = (await eligibility).map(result => result.value);
      if (loading !== request) return;
      memberRights = accountRights(accounts, access);
      individual = access;
      needsReload = false;
      notice(status, "");
    } catch (error) {
      if (loading !== request) return;
      state = undefined;
      memberRights = undefined;
      individual = undefined;
      notice(status, errors[error.message] ?? error.message, true);
    } finally {
      if (loading === request) {
        loading = undefined;
        render();
      }
    }
  }

  function accountRights(accounts, access) {
    if (accounts?.published !== true || !Array.isArray(accounts.groups) ||
        !Array.isArray(accounts.users) || !Array.isArray(access?.users)) return undefined;
    const active = new Map(accounts.users.filter(user => user.password_configured === true)
      .map(user => [user.name, user.uid]));
    const linked = new Set(access.users.filter(user => user.linked === true && user.syncing === false &&
      active.get(user.name) === user.uid).map(user => user.name));
    return new Map(accounts.groups.filter(group => validGroup(group) && Array.isArray(group.members)).map(group =>
      [group.gid, {name: group.name, linked: group.members.filter(name => linked.has(name)),
        unlinked: group.members.filter(name => !linked.has(name))}]));
  }

  function renderGroups(rules) {
    const current = new Map(state.groups.map(group => [group.gid, group]));
    const grants = new Map(rules.map(group => [group.gid, group]));
    const controls = new Map([...current, ...grants]);
    groupFields.replaceChildren();
    if (!controls.size) groupFields.append(node("p", "Nessun gruppo Linux disponibile.", "field-hint"));
    for (const [gid, group] of controls) {
      const row = node("div", undefined, "share-group-row");
      const label = node("label", group.name);
      const picker = node("select");
      picker.id = "share-permissions-group-" + gid;
      label.htmlFor = picker.id;
      picker.dataset.gid = gid;
      picker.dataset.name = group.name;
      const member = memberRights?.get(gid);
      const grant = grants.get(gid);
      const available = current.get(gid)?.name === group.name;
      if (available) {
        picker.append(...Array.from(permissions, ([value, text]) => option(value, text)));
      } else {
        picker.append(option("", permissions.get("")), option(grant.permission, permissions.get(grant.permission)));
      }
      picker.value = grant?.permission ?? "";
      let note = "Appartenenze o accessi SMB non disponibili.";
      if (!available) {
        note = "Il gruppo indicato non è più disponibile. Puoi rimuovere questa regola.";
      } else if (member?.name === group.name) {
        note = !member.linked.length && !member.unlinked.length ? "Nessun membro." : [
          member.linked.length ? "Abilitati su Samba · " + member.linked.join(", ") : "",
          member.unlinked.length ? "Da abilitare su Samba · " + member.unlinked.join(", ") : "",
        ].filter(Boolean).join(" · ");
      }
      const describedBy = picker.id + "-members";
      const detail = node("small", note, "field-hint");
      detail.id = describedBy;
      picker.setAttribute("aria-describedby", describedBy);
      const inherited = node("small", "", "field-hint");
      inherited.dataset.inheritedGid = gid;
      inherited.dataset.groupName = group.name;
      inherited.hidden = true;
      row.append(label, picker, detail, inherited);
      groupFields.append(row);
    }
  }

  function closeFolderBrowser() {
    browsing?.abort();
    browsing = folder = failedFolder = undefined;
    folderBrowser.hidden = true;
    browse.setAttribute("aria-expanded", "false");
  }

  async function readFolder(query, signal) {
    const url = "/api/files?" + query;
    for (const delay of [500, 1200, 0]) {
      try {
        return await window.revivalDashboard.request(url, undefined, signal);
      } catch (error) {
        if (!delay || signal.aborted ||
            !["storage_busy", "volume_unavailable"].includes(error.message)) throw error;
        await new Promise(resolve => setTimeout(resolve, delay));
        if (signal.aborted) throw error;
      }
    }
  }

  async function openFolder(path, offset = 0) {
    browsing?.abort();
    const request = new AbortController();
    browsing = request;
    const list = find("folder-list");
    const pathHeading = find("folder-path");
    const retry = find("folder-retry");
    failedFolder = undefined;
    retry.hidden = true;
    if (!offset) {
      pathHeading.textContent = path ? "Volume dati / " + path : "Volume dati";
      pathHeading.focus();
      list.replaceChildren();
    }
    const back = find("folder-back"), use = find("folder-use"), more = find("folder-more");
    back.disabled = use.disabled = more.disabled = true;
    notice(find("folder-status"), "Lettura cartelle…");
    try {
      const share = state.legacy.directory === "." ? state.legacy.name : "@volume";
      const query = new URLSearchParams({share, path, offset});
      const page = await readFolder(query, request.signal);
      if (browsing !== request) return;
      if (page.path !== path || !Array.isArray(page.entries)) throw new Error("Risposta cartelle non valida.");
      folder = page;
      const entries = page.entries.filter(item => item.kind === "directory" &&
        (path || item.name !== "amule"));
      for (const entry of entries) {
        const row = node("li");
        const button = node("button", entry.name, "button");
        const destination = path ? path + "/" + entry.name : entry.name;
        button.type = "button";
        button.disabled = !validDirectory(destination);
        if (button.disabled) button.title = "Percorso non utilizzabile in una condivisione Samba";
        button.addEventListener("click", () => openFolder(destination));
        row.append(button);
        list.append(row);
      }
      back.disabled = use.disabled = !path;
      more.hidden = page.next_offset == null;
      more.disabled = more.hidden;
      notice(find("folder-status"), list.children.length ? "" : "Nessuna sottocartella da mostrare.");
    } catch (error) {
      if (browsing === request) {
        failedFolder = {path, offset};
        retry.hidden = false;
        more.hidden = true;
        back.disabled = !path;
        notice(find("folder-status"), errors[error.message] ?? error.message, true);
      }
    }
  }

  function openEditor(index, remove, opener, main = false) {
    if (!state || saving || needsReload) return;
    const existing = state.shares[index];
    operation = {index, remove, opener, primary: main, revision: state.revision};
    find("editor-title").textContent = main ? `Modifica ${state.legacy.name}` :
      remove ? `Rimuovi ${existing.name}` : existing ? `Modifica ${existing.name}` : "Nuova condivisione";
    find("remove-text").hidden = !remove;
    find("remove-text").textContent = remove
      ? `La condivisione ${existing.name} non sarà più accessibile via SMB. I file restano nella cartella ${existing.directory}.` : "";
    find("edit-fields").hidden = remove;
    find("location-fields").hidden = main;
    find("primary-mode").hidden = !main;
    nameInput.disabled = directoryInput.disabled = remove || main;
    groupPrimary.checked = main && state.primary_groups !== null;
    closeFolderBrowser();
    save.textContent = remove ? "Rimuovi condivisione" : "Salva";
    save.classList.toggle("danger", remove);
    save.classList.toggle("primary", !remove);
    if (!remove) {
      nameInput.value = existing?.name ?? "";
      directoryInput.value = existing?.directory ?? "";
      encryption.value = (main ? state.legacy.encryption : existing?.encryption) ?? "required";
      renderGroups((main ? state.primary_groups : existing?.groups) ?? []);
    }
    notice(report, "");
    editor.showModal();
    updateControls();
    (remove ? cancel : main ? groupPrimary : nameInput).focus();
  }

  function changedGroups() {
    return Array.from(groupFields.querySelectorAll("select")).filter(control => control.value)
      .map(control => ({gid: Number(control.dataset.gid), name: control.dataset.name, permission: control.value}));
  }

  function changedShare(index) {
    const name = nameInput.value;
    const directory = directoryInput.value;
    if (!validDirectory(directory)) {
      throw new Error("Inserisci un percorso relativo valido, per esempio Multimedia/Video.");
    }
    const taken = state.shares.some((share, position) =>
      position !== index && share.name.toLowerCase() === name.toLowerCase());
    if (taken || name.toLowerCase() === state.legacy.name.toLowerCase()) {
      throw new Error("Esiste già una condivisione con questo nome.");
    }
    if (state.shares.some((share, position) => position !== index && share.directory.toLowerCase() === directory.toLowerCase())) {
      throw new Error("Questa cartella ha già una condivisione con permessi di gruppo.");
    }
    return {name, directory, groups: changedGroups(), encryption: encryption.value};
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!operation || save.disabled) return;
    const {index, remove, revision, primary: main} = operation;
    const shares = state.shares.slice();
    const payload = {revision, shares};
    try {
      if (main) {
        payload.primary_groups = groupPrimary.checked ? changedGroups() : null;
        payload.primary_encryption = encryption.value;
      } else if (remove) {
        shares.splice(index, 1);
      } else {
        const change = changedShare(index);
        if (index < 0) shares.push(change);
        else shares[index] = change;
      }
    } catch (error) {
      notice(report, error.message, true);
      return;
    }
    saving = true;
    updateControls();
    notice(report, "Applicazione della configurazione Samba…");
    let updated = false;
    try {
      state = snapshot(await window.revivalDashboard.request(endpoint + "?action=save", payload));
      updated = true;
      editor.close();
      render();
      notice(status, remove ? "Condivisione rimossa." : "Configurazione Samba salvata.");
    } catch (error) {
      needsReload = error.status === 409 || !error.status || error.status >= 500;
      const label = errors[error.message] ?? error.message;
      notice(report, needsReload ? label + " Chiudi e ricarica prima di riprovare." : label, true);
    } finally {
      saving = false;
      updateControls();
      if (updated && active) {
        const button = main ? primary : remove ? null : rows.children[index < 0 ? shares.length - 1 : index]?.querySelector("button");
        (button ?? (add.disabled ? reload : add)).focus();
      }
    }
  });

  form.addEventListener("input", updateControls);
  editor.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
  editor.addEventListener("close", () => {
    const opener = operation?.opener;
    closeFolderBrowser();
    operation = undefined;
    updateControls();
    if (active && !saving && opener?.isConnected) opener.focus();
  });
  cancel.addEventListener("click", () => editor.close());
  reload.addEventListener("click", load);
  pathInput.addEventListener("input", renderPublications);
  add.addEventListener("click", () => openEditor(-1, false, add));
  primary.addEventListener("click", () => openEditor(-1, false, primary, true));
  browse.addEventListener("click", () => {
    if (!folderBrowser.hidden) {
      closeFolderBrowser();
      browse.focus();
      return;
    }
    folderBrowser.hidden = false;
    browse.setAttribute("aria-expanded", "true");
    openFolder(validDirectory(directoryInput.value) ? directoryInput.value : "");
  });
  find("folder-back").addEventListener("click", () => openFolder((failedFolder?.path ?? folder.path).split("/").slice(0, -1).join("/")));
  find("folder-retry").addEventListener("click", () => openFolder(failedFolder.path, failedFolder.offset));
  find("folder-use").addEventListener("click", () => {
    directoryInput.value = folder.path;
    closeFolderBrowser();
    updateControls();
    directoryInput.focus();
  });
  find("folder-more").addEventListener("click", () => openFolder(folder.path, folder.next_offset));
  document.addEventListener("revival-view", ({detail}) => {
    const showing = detail.view === "share-permissions" && detail.administrator;
    if (showing === active) return;
    active = showing;
    if (active) {
      load();
    } else {
      loading?.abort();
      loading = undefined;
      individual = undefined;
      pathInput.value = "";
      find("publications").replaceChildren();
      find("impact").textContent = "";
      if (editor.open && !saving) editor.close();
    }
  });
})();
