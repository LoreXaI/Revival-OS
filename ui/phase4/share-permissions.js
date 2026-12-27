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
  const person = find("person");
  const people = new Map();
  const modes = new Map([["read-only", "Sola lettura"], ["read-write", "Lettura e scrittura"]]);
  const permissions = new Map([
    ["", "Nessun accesso diretto"],
    ["read", "Sola lettura"],
    ["write", "Lettura e scrittura"],
  ]);
  const encryptionLabels = new Map([["required", "Obbligatoria"], ["if_required", "Su richiesta"]]);
  const privateLimit = 6;
  const privateGroup = find("private-group");
  const privateMode = find("private-mode");
  const privateSave = find("private-save");
  const privateStatus = find("private-status");
  const privateVolumes = new Map([["ready", "Disponibile"], ["read-only", "Sola lettura"],
    ["unavailable", "Non disponibile"]]);
  const privateModes = new Map([["read", "Sola lettura"], ["write", "Lettura e scrittura"], ["off", "Revocato"]]);
  const pendingArea = "Creazione interrotta. Area non pubblicata.";
  const cancelCreation = "Annulla creazione";
  const errors = {
    private_area_pending: pendingArea,
    private_area_invalid: "Verifica il gruppo e la modalità di accesso.",
    private_area_unavailable: "Area privata non disponibile. Verifica il volume e il gruppo.",
    private_area_conflict: "Il nome SMB o il gruppo è già in uso.",
    private_area_limit: `Sono già presenti ${privateLimit} aree private.`,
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

  function privateGroupAllowed(name, gid) {
    return typeof name === "string" && /^[a-z][a-z0-9_-]{0,23}$/.test(name) && name !== "revival-admin" &&
      Number.isInteger(gid) && gid > 3100 && gid <= 3355;
  }

  function validPrivate(data) {
    if (!("private_volume" in data || "private_areas" in data || "private_catalog_error" in data)) return true;
    const areas = data.private_areas;
    const unique = (rows, key) => new Set(rows.map(row => row?.[key])).size === rows.length;
    return privateVolumes.has(data.private_volume) && Array.isArray(areas) && areas.length <= privateLimit &&
      (data.private_catalog_error === undefined || data.private_catalog_error === false ||
        (data.private_catalog_error === true && data.private_volume === "unavailable" && !areas.length)) &&
      unique(data.groups, "gid") && unique(data.groups, "name") && unique(areas, "gid") &&
      areas.every(area => area && privateGroupAllowed(area.group, area.gid) &&
        area.name === `Privato-${area.gid}` && privateModes.has(area.mode) && typeof area.available === "boolean" &&
        Array.isArray(area.members) && area.members.every(name => typeof name === "string" && name) &&
        (area.conflict === undefined || area.conflict === false || (area.conflict === true && !area.available)) &&
        (area.pending === undefined || area.pending === false ||
          (area.pending === true && area.mode === "off" && !area.available && !area.members.length)));
  }

  function snapshot(data) {
    if (!/^[a-f0-9]{64}$/.test(data?.revision) || typeof data.legacy?.name !== "string" ||
        typeof data.legacy?.directory !== "string" || typeof data.writable !== "boolean" ||
        !encryptionLabels.has(data.legacy.encryption ?? "required") ||
        !Array.isArray(data.groups) || !data.groups.every(validGroup) || !validPrivate(data) ||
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
    renderPrivate();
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
    updatePrivateControls(unavailable || editor.open || !active);
    person.disabled = unavailable || !people.size;
    if (needsReload && person.value) {
      person.value = "";
      find("publications").replaceChildren(node("p", "Ricarica i permessi per aggiornare le regole."));
    }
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

  function privateChoice() {
    const gid = Number(privateGroup.value);
    const area = state?.private_areas?.find(item => item.gid === gid);
    const group = state?.groups.find(item => item.gid === gid);
    const allowed = [];
    if (group && state.private_areas && privateGroupAllowed(group.name, gid) &&
        (!area || (area.group === group.name && !area.conflict))) {
      if (!area || area.pending) {
        if (state.private_volume === "ready" && (area || state.private_areas.length < privateLimit))
          allowed.push("read", "write");
      } else if (area.available && state.private_volume !== "unavailable") {
        allowed.push("read");
        if (state.private_volume === "ready") allowed.push("write");
      }
    }
    // Both actions use the saved group identity, even after it has been retired.
    if (area) allowed.push(area.pending ? "cancel" : "off");
    return {area, gid, group: area?.group ?? group?.name, allowed};
  }

  function updatePrivateControls(disabled) {
    const {area, allowed} = privateChoice();
    privateGroup.disabled = disabled || privateGroup.options.length < 2;
    privateMode.disabled = privateGroup.disabled || !allowed.some(mode => mode !== area?.mode);
    privateSave.disabled = privateMode.disabled || !allowed.includes(privateMode.value) || privateMode.value === area?.mode;
    if (area?.pending) {
      privateSave.textContent = privateMode.value === "cancel" ? cancelCreation :
        privateMode.value ? "Riprova creazione" : "Scegli un’azione";
    } else {
      privateSave.textContent = !privateGroup.value ? "Salva area" : !area ? "Crea area" :
        privateMode.value === "off" ? "Revoca accesso" : "Salva accesso";
    }
  }

  function renderPrivate() {
    const list = find("private-list");
    const info = find("private-state");
    find("private").hidden = !active || !state?.private_areas;
    list.replaceChildren();
    info.textContent = "";
    privateGroup.replaceChildren();
    privateMode.replaceChildren();
    notice(privateStatus, "");
    if (find("private").hidden) return;
    if (state.private_catalog_error) {
      info.textContent = "Catalogo privato non disponibile. Le condivisioni ordinarie restano attive secondo la loro configurazione.";
      return;
    }
    const areas = state.private_areas;
    const volume = privateVolumes.get(state.private_volume);
    const service = state.samba === "stopped" ? "Fermo" : modes.get(state.samba) ?? "Stato sconosciuto";
    info.textContent = `Aree assegnate · ${areas.length}/${privateLimit} · Aree sul volume dati · ${volume} · Servizio SMB · ${service}.`;
    if (state.private_volume === "read-only" || state.samba === "read-only" || state.mount === "read-only")
      info.textContent += " La sola lettura limita anche le aree configurate in scrittura.";
    if (areas.some(area => area.pending))
      info.textContent += " Puoi annullare una creazione interrotta solo se il NAS verifica che il percorso non esiste sul volume.";
    privateGroup.append(option("", "Scegli un gruppo"));
    for (const area of areas) {
      const current = state.groups.some(group => group.gid === area.gid && group.name === area.group);
      const item = node("li");
      item.append(node("strong", area.name), ` · ${area.group} · `,
        area.pending ? pendingArea : `Accesso configurato · ${privateModes.get(area.mode)}`);
      if (area.conflict)
        item.append(node("small", "Nome SMB già in uso. Area non pubblicata.", "field-hint"));
      else if (area.pending && current)
        item.append(node("small", state.private_volume === "ready" ? "Scegli di nuovo l’accesso per riprovare." :
          "Per riprovare serve il volume dati in lettura e scrittura.", "field-hint"));
      else if (!current || !area.available || state.private_volume === "unavailable")
        item.append(node("small", current ? "Area non disponibile" : "Gruppo non disponibile", "field-hint"));
      else if (area.mode !== "off")
        item.append(node("small", area.members.length ? "Membri autorizzati · " + area.members.join(", ") :
          "Nessun membro abilitato su Samba. Area non pubblicata.", "field-hint"));
      list.append(item);
      privateGroup.append(option(area.gid, `${area.group} · ${area.name}`));
    }
    if (areas.length < privateLimit && state.private_volume === "ready") {
      for (const group of state.groups) {
        if (privateGroupAllowed(group.name, group.gid) &&
            !areas.some(area => area.gid === group.gid))
          privateGroup.append(option(group.gid, `${group.name} · Nuova area`));
      }
    }
    if (privateGroup.options.length === 1 && state.private_volume === "ready")
      notice(privateStatus, "Nessun gruppo idoneo disponibile. Verifica Utenti e gruppi, poi ricarica.");
  }

  privateGroup.addEventListener("change", () => {
    const {area, allowed} = privateChoice();
    privateMode.replaceChildren(option("", area?.pending ? "Scegli un’azione" : "Scegli l’accesso"));
    for (const mode of allowed) privateMode.append(option(mode, mode === "cancel" ? cancelCreation : privateModes.get(mode)));
    privateMode.value = allowed.includes(area?.mode) ? area.mode : "";
    updateControls();
  });
  privateMode.addEventListener("change", updateControls);
  find("private-form").addEventListener("submit", async event => {
    event.preventDefault();
    updateControls();
    if (privateSave.disabled) return;
    const {group, gid} = privateChoice();
    const mode = privateMode.value;
    const previous = state;
    saving = true;
    updateControls();
    notice(privateStatus, "Applicazione della configurazione Samba…");
    try {
      const data = await window.revivalDashboard.request(endpoint + "?action=save", {
        revision: state.revision, private_area: {group, gid, mode},
      });
      if (!active || previous !== state || loading) return;
      const updated = snapshot(data);
      const saved = updated.private_areas?.find(area => area.gid === gid);
      const confirmed = mode === "cancel" ? updated.private_areas && !updated.private_catalog_error && !saved :
        saved && !saved.pending && saved.group === group && saved.mode === mode;
      if (!confirmed)
        throw new Error("Modifica dell’area privata non confermata.");
      state = updated;
      render();
      notice(privateStatus, mode === "cancel" ? "Creazione annullata." :
        mode === "off" ? "Accesso revocato. Dati conservati." : "Configurazione dell’area salvata.");
    } catch (error) {
      if (!active || previous !== state || loading) return;
      needsReload = true;
      const code = error.code ?? error.message;
      const label = mode === "cancel" && code === "private_area_pending" ?
        "Annullamento non consentito. Il percorso esiste già o il NAS non può verificarne l’assenza." :
        errors[code] ?? errors[error.message] ?? error.message;
      // Even a failed creation can reserve a GID and change the revision. Never repeat the POST.
      const refreshed = await load();
      if (active && refreshed === true) notice(state.private_areas ? privateStatus : status, label, true);
      if (active && refreshed === false) notice(status, label + " Ricarica prima di riprovare.", true);
    } finally {
      saving = false;
      updateControls();
    }
  });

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

  function listPeople(accounts, access) {
    const previous = person.value;
    people.clear();
    person.replaceChildren(option("", "Tutte le regole"));
    if (accounts?.published === true && Array.isArray(accounts.users)) {
      for (const user of accounts.users) {
        if (typeof user?.name === "string" && user.name && Number.isSafeInteger(user.uid))
          people.set(user.name, {user});
      }
    }
    if (Array.isArray(access?.users)) {
      for (const grant of access.users) {
        if (typeof grant?.name !== "string" || !grant.name) continue;
        const entry = people.get(grant.name) ?? {};
        if (entry.grant || (entry.user && (grant.linked !== true || grant.uid !== entry.user.uid)))
          entry.conflict = true;
        entry.grant = grant;
        people.set(grant.name, entry);
      }
    }
    for (const name of [...people.keys()].sort()) person.append(option(name, name));
    if (people.has(previous)) person.value = previous;
  }

  function personRules({user, grant, conflict}) {
    const current = Array.isArray(individual?.users) && individual.revision && individual.revision === state.access_revision &&
      individual.share === state.legacy.name;
    if (!current || conflict || (grant?.linked && !user))
      return {note: "Identità o revisione da verificare. Ricarica i permessi."};
    if (!grant) return {note: "Nessun account Samba collegato a questo utente Linux."};
    if (grant.linked && (grant.syncing !== false || user.password_configured !== true))
      return {note: grant.syncing ? "Account Samba in sincronizzazione." : "Password Linux bloccata o non verificata."};
    const groups = new Map();
    if (grant.linked) {
      for (const {gid, name} of state.groups) {
        const members = memberRights?.get(gid);
        if (members?.name !== name) return {note: "Elenco dei gruppi cambiato. Ricarica i permessi."};
        if (members.linked.includes(user.name)) groups.set(gid, name);
      }
    }
    return {grant, groups, note: !grant.linked ? "Account solo Samba." :
      groups.size ? "Gruppi Linux nelle condivisioni · " + [...groups.values()].join(", ") :
        "Nessun gruppo di condivisione associato."};
  }

  function personGrant(share, profile, main) {
    if (!profile.grant) return "Regole personali non verificabili";
    const {grant, groups} = profile;
    const matches = share.groups === null
      ? [permissions.has(grant.permission) && grant.permission ? "Regola individuale · " + permissions.get(grant.permission) : ""]
      : share.groups.filter(rule => groups.get(rule.gid) === rule.name)
        .map(rule => rule.name + " · " + permissions.get(rule.permission));
    const text = matches.join(", ") || "Nessuna regola associata";
    if (!main) return text;
    const primary = permissions.get(grant.primary_permission) ??
      (grant.primary_permission === "none" ? "Nessun permesso" : "Non disponibile");
    if (share.groups === null && ["read", "write"].includes(grant.permission) &&
        grant.permission === grant.primary_permission) return text;
    return text + " · Permesso principale riportato dal NAS · " + primary;
  }

  function renderPublications() {
    const panel = find("publications");
    panel.replaceChildren();
    if (!active || !state || loading || needsReload) return;
    const directory = pathInput.value || ".";
    if (directory !== "." && !validDirectory(directory)) {
      panel.append(node("p", "Inserisci un percorso relativo valido.", "field-hint"));
      return;
    }
    const mount = state.mount === "unmounted" ? "Smontato" : modes.get(state.mount) ?? "Stato sconosciuto";
    const samba = state.samba === "stopped" ? "Fermo" : modes.get(state.samba) ?? "Stato sconosciuto";
    panel.append(node("p", `Volume dati · ${mount}`), node("p", `Servizio SMB · ${samba}`));
    const selected = people.get(person.value);
    const profile = selected && personRules(selected);
    if (profile) {
      const summary = node("div", undefined, "person-summary");
      summary.append(node("strong", person.value), node("span", profile.note),
        node("small", "I permessi del filesystem, SFTP ed Esplora file vanno verificati separatamente.", "field-hint"));
      panel.prepend(summary);
    }
    const shares = [{...state.legacy, groups: state.primary_groups}, ...state.shares];
    const list = node("ul", undefined, "publication-rules");
    for (const share of shares) {
      if (!covers(share.directory, directory)) continue;
      const via = share.directory === directory ? "Diretta" :
        "Tramite " + (share.directory === "." ? "la radice del volume" : share.directory);
      const protection = encryptionLabels.get(share.encryption ?? "required").toLowerCase();
      const item = node("li");
      item.append(node("strong", `${share.name} · ${via}`), node("div", profile ? personGrant(share, profile, share === shares[0]) : configuredGrants(share)),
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
    find("publications").replaceChildren();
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
      listPeople(accounts, access);
      needsReload = false;
      notice(status, "");
      return true;
    } catch (error) {
      if (loading !== request) return;
      state = undefined;
      memberRights = undefined;
      individual = undefined;
      listPeople();
      notice(status, errors[error.message] ?? error.message, true);
      return false;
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
  person.addEventListener("input", renderPublications);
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
      renderPrivate();
      individual = undefined;
      memberRights = undefined;
      listPeople();
      pathInput.value = "";
      find("publications").replaceChildren();
      find("impact").textContent = "";
      if (editor.open && !saving) editor.close();
    }
  });
})();
