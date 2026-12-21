"use strict";

(() => {
  const panel = document.querySelector("#accounts");
  const dialog = panel.querySelector("#accounts-dialog");
  const title = panel.querySelector("#accounts-dialog-title");
  const description = panel.querySelector("#accounts-dialog-description");
  const editor = panel.querySelector("#accounts-editor");
  const name = panel.querySelector("#accounts-name");
  const password = panel.querySelector("#accounts-password");
  const members = panel.querySelector("#accounts-member-list");
  const submit = panel.querySelector("#accounts-submit");
  const reload = panel.querySelector("#accounts-reload");
  const message = panel.querySelector("#accounts-message");
  const status = panel.querySelector("#accounts-status");
  const volume = panel.querySelector("#accounts-volume");
  panel.querySelector("#accounts-publications").hidden = document.body.dataset.dashboardListener !== "lan";
  const login = panel.querySelector("#accounts-login");
  const users = panel.querySelector("#accounts-users");
  const groups = panel.querySelector("#accounts-groups");
  const newUser = panel.querySelector("#accounts-new-user");
  const newGroup = panel.querySelector("#accounts-new-group");
  const accountName = /^[a-z][a-z0-9_-]{0,23}$/;
  const revision = /^[0-9a-f]{64}$/;
  const adminGroup = "revival-admin";
  let state = null;
  let samba = null;
  const temporary = "Permesso temporaneamente non disponibile";
  let generation = 0;
  let busy = false;
  let operation = null;
  let opener;

  const errors = {
    revision_conflict: "Gli utenti o i gruppi sono cambiati. Rileggi prima di riprovare.",
    identity_conflict: "Il nome o l'identità numerica è già assegnata o riservata.",
    account_limit: "Sono esauriti gli identificatori disponibili per gli utenti.",
    group_limit: "Sono esauriti gli identificatori disponibili per i gruppi.",
    last_admin: "Deve rimanere almeno un amministratore con password attiva.",
    samba_link_must_be_revoked: "Revoca prima l’accesso a Samba dalla pagina Utenti Samba.",
    samba_restart_unavailable: "Samba non può riavviarsi. Verifica lo stato del volume e del servizio, poi riprova.",
    linked_password_unconfirmed: "Aggiornamento con Samba non confermato. Controlla lo stato e ripeti l’impostazione della password.",
    invalid_native_account_request: "Controlla il nome, la password o i membri del gruppo.",
    verified_state_or_lock_required: "La partizione di stato non è verificata o è in uso.",
    publication_lock_unavailable: "Un aggiornamento delle identità è in corso. Rileggi tra poco.",
    native_persistence_unconfirmed: "Salvataggio non confermato. Rileggi lo stato.",
    native_projection_failed_restart_required: "Aggiornamento salvato ma identità Linux non pubblicate. Serve ripubblicarle da console.",
  };

  function node(tag, content, className) {
    const value = document.createElement(tag);
    if (content !== undefined) value.textContent = content;
    if (className) value.className = className;
    return value;
  }

  function action(label, person, callback, disabled = false) {
    const button = node("button", label, "button");
    button.type = "button";
    button.setAttribute("aria-label", `${label} · ${person}`);
    button.dataset.accountAction = "";
    button.disabled = disabled;
    if (disabled) button.dataset.protected = "";
    button.addEventListener("click", () => callback(button));
    return button;
  }

  function disclosure(id, label, buttons, hint) {
    const menu = node("details", undefined, "identity-row-actions");
    const toggle = node("summary", "Gestisci");
    toggle.id = id;
    toggle.setAttribute("aria-label", label);
    const actions = node("div", undefined, "identity-row-buttons");
    actions.append(...buttons);
    if (hint) actions.append(node("small", hint, "field-hint"));
    menu.append(toggle, actions);
    return menu;
  }

  function usersByName() {
    return new Map(state.users.map(user => [user.name, user]));
  }

  function eligibleAdmins() {
    const index = usersByName();
    return state.groups.find(group => group.name === adminGroup).members
      .filter(member => index.get(member)?.password_configured);
  }

  function table(headers, rows, heading) {
    const grid = node("table", undefined, "identity-table");
    grid.setAttribute("role", "table");
    grid.setAttribute("aria-labelledby", heading);
    const head = node("thead");
    const columns = node("tr");
    columns.setAttribute("role", "row");
    for (const label of headers) {
      const cell = node("th", label);
      cell.scope = "col";
      cell.setAttribute("role", "columnheader");
      columns.append(cell);
    }
    head.append(columns);
    const body = node("tbody");
    body.setAttribute("role", "rowgroup");
    for (const row of rows) {
      row.setAttribute("role", "row");
      for (let index = 0; index < row.cells.length; index += 1) {
        const cell = row.cells[index];
        cell.setAttribute("role", index === 0 ? "rowheader" : "cell");
        if (index > 0) cell.dataset.label = headers[index];
      }
    }
    body.append(...rows);
    grid.append(head, body);
    return grid;
  }

  function validate(doc) {
    const validId = id => Number.isSafeInteger(id) && id > 0;
    const validNames = data => Array.isArray(data) && data.every(member => typeof member === "string" && accountName.test(member));
    if (doc?.schema !== 1 || typeof doc.revision !== "string" || !revision.test(doc.revision) ||
        typeof doc.initialized !== "boolean" || typeof doc.published !== "boolean" ||
        !Array.isArray(doc.users) || !Array.isArray(doc.groups) ||
        doc.users.some(user => typeof user?.name !== "string" || !accountName.test(user.name) || !validId(user.uid) || !validId(user.gid) ||
          typeof user.password_configured !== "boolean") ||
        doc.groups.some(group => typeof group?.name !== "string" || !accountName.test(group.name) || !validId(group.gid) || !validNames(group.members)) ||
        doc.groups.filter(group => group.name === adminGroup).length !== 1)
      throw new Error("L'elenco delle identità Linux non è disponibile.");
    return doc;
  }

  function primaryLabel(user, grant) {
    if (!grant) return "Non collegato";
    if (grant.syncing) return "Sospeso";
    if (!user.password_configured) return "Password bloccata";
    const unknown = "Permesso non disponibile";
    if (!state.published || (grant.uid !== undefined && grant.uid !== user.uid)) return unknown;

    let permission = grant.primary_permission;
    if (permission === "unavailable") return temporary;
    if (permission === undefined) {
      // Older reports include the saved rule only. Group membership alone says nothing about a grant.
      if (samba.primary_by_group) return "Ereditato dai gruppi";
      permission = grant.permission === "groups" ? "none" : grant.permission;
    }
    if (permission === "none") return "Nessun permesso";
    if (permission === "write" && samba.writable) return "Lettura e scrittura";
    if (permission === "read" || permission === "write") return "Sola lettura";
    return unknown;
  }

  function render() {
    volume.hidden = !state || !samba || samba.writable;
    if (!state) {
      status.textContent = "";
      users.replaceChildren();
      groups.replaceChildren();
    } else if (!state.initialized) {
      status.textContent = "Nessun utente Linux gestito.";
    } else {
      status.textContent = state.published
        ? "Identità persistenti attive"
        : "Identità salvate, pubblicazione Linux da ripristinare";
    }
    status.dataset.level = state?.initialized && !state.published ? "warning" : "";
    status.classList.toggle("good", state?.published === true);

    if (state) {
      const admins = new Set(eligibleAdmins());
      const adminMembers = new Set(state.groups.find(group => group.name === adminGroup).members);
      const lastAdmin = user => admins.size === 1 && admins.has(user.name);
      const userRows = state.users.map(user => {
        const row = node("tr");
        const label = node("th", user.name);
        label.scope = "row";
        const technical = node("details", undefined, "identity-technical");
        technical.append(node("summary", "Identità POSIX"), node("small", `UID ${user.uid} · GID ${user.gid}`));
        label.append(node("small", adminMembers.has(user.name) ? "Amministratore web" : "Utente Linux", "field-hint"), technical);
        const credential = node("td");
        const passwordState = node("span", user.password_configured ? "Attiva" : "Bloccata", "identity-state");
        passwordState.dataset.active = String(user.password_configured);
        credential.append(passwordState);
        const groupList = state.groups.filter(group => group.members.includes(user.name)).map(group => group.name);
        const memberships = node("td", groupList.length ? groupList.join(", ") : "Nessun gruppo gestito");
        const smb = node("td");
        smb.dataset.sambaGrant = "";
        if (samba) {
          const grant = samba.users.find(row => row?.linked === true && row.name === user.name);
          const link = node("a", primaryLabel(user, grant));
          link.href = "#access";
          smb.append(link, node("small", samba.share, "field-hint"));
          if (grant && (grant.uid === undefined || grant.uid === user.uid) &&
              (grant.permission === "write" || grant.permission === "read")) {
            const saved = grant.permission === "write" ? "Lettura e scrittura" : "Sola lettura";
            const inactive = samba.primary_by_group ? " (inattiva)" : "";
            smb.append(node("small", `Regola individuale salvata${inactive} · ${saved}`, "field-hint"));
          }
        } else {
          smb.textContent = temporary;
        }
        const controls = node("td");
        const remove = action("Rimuovi utente", user.name, button => openEditor(button, "account-remove", user.name), lastAdmin(user));
        remove.classList.add("identity-destructive");
        controls.append(disclosure(`accounts-user-${user.name}`, `Gestisci utente ${user.name}`, [
          action("Imposta password", user.name, button => openEditor(button, "account-password", user.name)),
          action("Blocca password", user.name, button => openEditor(button, "account-lock", user.name),
            lastAdmin(user) || !user.password_configured),
          remove,
        ]));
        if (lastAdmin(user)) controls.append(node("small", "Ultimo amministratore attivo", "field-hint"));
        row.append(label, credential, memberships, smb, controls);
        return row;
      });
      users.replaceChildren(userRows.length
        ? table(["Utente", "Password", "Gruppi", "Concessione Samba", "Azioni"], userRows, "accounts-users-heading")
        : node("p", "Aggiungi un utente per assegnare una password o un gruppo.", "identity-empty"));
      const groupRows = state.groups.map(group => {
        const row = node("tr");
        const label = node("th", group.name);
        label.scope = "row";
        if (group.name === adminGroup) label.append(node("small", "Amministratori web", "field-hint"));
        const id = node("td", String(group.gid));
        const assigned = node("td", group.members.length ? group.members.join(", ") : "Nessun membro");
        const controls = node("td");
        const buttons = [action("Modifica membri", group.name, button => openEditor(button, "group-members", group.name),
          state.users.length === 0)];
        if (group.name !== adminGroup) {
          const remove = action("Rimuovi gruppo", group.name, button => openEditor(button, "group-remove", group.name));
          remove.classList.add("identity-destructive");
          buttons.push(remove);
        }
        controls.append(disclosure(`accounts-group-${group.name}`, `Gestisci gruppo ${group.name}`, buttons,
          group.name === adminGroup ? "Gruppo riservato" : ""));
        row.append(label, id, assigned, controls);
        return row;
      });
      groups.replaceChildren(table(["Nome", "GID", "Membri", "Azioni"], groupRows, "accounts-groups-heading"));
    }

    updateControls();
  }

  function updateControls() {
    const ready = state && (!state.initialized || state.published);
    reload.disabled = busy;
    newUser.disabled = busy || !ready;
    newGroup.disabled = busy || !ready;
    for (const button of panel.querySelectorAll("[data-account-action]"))
      button.disabled = busy || !ready || button.hasAttribute("data-protected");
  }

  function openEditor(button, kind, selected) {
    if (busy || !state || (state.initialized && !state.published)) return;
    const menu = button.closest(".identity-row-actions");
    opener = menu?.querySelector("summary") ?? button;
    operation = {kind, selected, revision: state.revision};
    editor.reset();
    name.setCustomValidity("");
    password.setCustomValidity("");
    members.replaceChildren();
    panel.querySelector("#accounts-name-field").hidden = !kind.endsWith("create");
    name.required = kind.endsWith("create");
    panel.querySelector("#accounts-password-field").hidden = kind !== "account-password";
    password.required = kind === "account-password";
    panel.querySelector("#accounts-members").hidden = kind !== "group-members";
    const form = {
      "account-create": ["Aggiungi utente Linux", "La password resta bloccata finché non ne imposti una."],
      "account-password": [`Imposta password di ${selected}`, "Usa 12–128 caratteri ASCII stampabili. La modifica aggiorna anche la credenziale Samba se l’utente è collegato."],
      "account-lock": [`Blocca password di ${selected}`, "L'utente perde l'accesso con password. L'identità e i gruppi restano assegnati."],
      "account-remove": [`Rimuovi ${selected}`, "L'utente perde i gruppi e l'accesso Linux. I file conservano il loro proprietario numerico."],
      "group-create": ["Aggiungi gruppo Linux", "Il gruppo riceve un identificatore stabile."],
      "group-members": [`Membri di ${selected}`, selected === adminGroup ? "Questo gruppo assegna il ruolo amministratore web." : "Seleziona tutti gli utenti che devono appartenere al gruppo."],
      "group-remove": [`Rimuovi ${selected}`, "La rimozione revoca l'appartenenza. I file mantengono il loro gruppo numerico."],
    }[kind];
    title.textContent = form[0];
    description.textContent = form[1];
    if (kind === "group-members") {
      const list = state.groups.find(group => group.name === selected);
      const valid = eligibleAdmins();
      for (const user of state.users) {
        const label = node("label");
        const control = node("input");
        control.type = "checkbox";
        control.value = user.name;
        control.checked = list.members.includes(user.name);
        control.disabled = selected === adminGroup && valid.length === 1 && valid[0] === user.name;
        label.append(control, document.createTextNode(" " + user.name));
        members.append(label);
      }
    }
    submit.textContent = kind.endsWith("remove") ? "Rimuovi" : kind.endsWith("lock") ? "Blocca" : "Salva";
    submit.classList.toggle("danger", kind.endsWith("remove"));
    dialog.showModal();
    if (menu) menu.open = false;
    (name.required ? name : password.required ? password : panel.querySelector("#accounts-cancel")).focus();
  }

  async function request(kind, body, returnTo) {
    if (busy || panel.hidden || !window.revivalDashboard.canRead()) return;
    const current = ++generation;
    busy = true;
    samba = null;
    volume.hidden = true;
    for (const cell of users.querySelectorAll("[data-samba-grant]")) cell.textContent = temporary;
    updateControls();
    login.hidden = true;
    message.textContent = kind ? "Salvataggio in corso…" : "Lettura in corso…";
    try {
      // Only GETs are retried. Re-read both snapshots after concurrent publication.
      if (kind) {
        const updated = await window.revivalDashboard.request("/api/accounts?action=" + kind, body);
        if (current !== generation) return;
        state = validate(updated);
      }
      const delays = [0, 400, 1200];
      for (const delay of delays) {
        if (delay) await new Promise(resolve => setTimeout(resolve, delay));
        if (current !== generation) return;
        if (!window.revivalDashboard.canRead()) {
          state = samba = null;
          return;
        }
        if (!kind || delay) {
          let result;
          try {
            result = await window.revivalDashboard.request("/api/accounts");
          } catch (error) {
            if (current !== generation) return;
            if (error.status !== 503) throw error;
            if (delay === delays.at(-1)) throw new Error(temporary);
            samba = null;
            render();
            message.textContent = temporary;
            continue;
          }
          if (current !== generation) return;
          state = validate(result);
          samba = null;
          render();
        }
        let shares;
        try {
          shares = await window.revivalDashboard.request("/api/access");
        } catch (error) {
          if (error.status === 401 || error.status === 403) throw error;
          if (error.status !== 503) break;
        }
        if (current !== generation) return;
        if (typeof shares?.share === "string" && typeof shares.writable === "boolean" && Array.isArray(shares.users)) {
          samba = shares;
          const unsettled = state.users.some(user => {
            const grant = samba.users.find(row => row?.linked === true && row.name === user.name);
            return primaryLabel(user, grant) === temporary;
          });
          if (!unsettled) break;
          render();
        }
        message.textContent = temporary;
      }
      if (current !== generation) return;
      message.textContent = kind ? "Aggiornamento salvato. L'accesso con password può richiedere un nuovo login." : "";
    } catch (error) {
      if (current !== generation) return;
      state = samba = null;
      login.hidden = error.status !== 401;
      message.textContent = error.status === 401
        ? "La sessione è terminata. Accedi di nuovo e rileggi le identità."
        : errors[error.message] ?? (kind ? `${error.message} Rileggi prima di riprovare.` : error.message);
    } finally {
      if (current !== generation) return;
      const focus = document.activeElement;
      busy = false;
      render();
      if (returnTo && !panel.hidden && (focus === document.body || dialog.contains(focus) || focus.id === returnTo)) {
        const fallback = kind.startsWith("group") ? newGroup : newUser;
        const target = document.getElementById(returnTo) ?? fallback;
        (target.disabled ? reload : target).focus();
      }
    }
  }

  dialog.addEventListener("close", () => {
    editor.reset();
    operation = null;
    if (opener?.isConnected) opener.focus();
  });
  panel.querySelector("#accounts-cancel").addEventListener("click", () => dialog.close());
  newUser.addEventListener("click", event => openEditor(event.currentTarget, "account-create"));
  newGroup.addEventListener("click", event => openEditor(event.currentTarget, "group-create"));
  reload.addEventListener("click", () => request());

  editor.addEventListener("submit", event => {
    event.preventDefault();
    if (!operation) return;
    const {kind, selected, revision: expected} = operation;
    const chosen = selected ?? name.value.trim();
    if (name.required && !accountName.test(chosen)) {
      name.setCustomValidity("Usa una lettera minuscola seguita da lettere, cifre, trattino o underscore.");
      name.reportValidity();
      return;
    }
    const body = {revision: expected, name: chosen};
    if (kind === "account-password") {
      if (password.value.length < 12 || password.value.length > 128 || /[^ -~]/.test(password.value)) {
        password.setCustomValidity("Usa 12–128 caratteri ASCII stampabili.");
        password.reportValidity();
        return;
      }
      body.password = password.value;
    }
    if (kind === "group-members")
      body.members = Array.from(members.querySelectorAll("input:checked"), item => item.value);
    dialog.close();
    request(kind, body, opener?.id);
  });
  name.addEventListener("input", () => name.setCustomValidity(""));
  password.addEventListener("input", () => password.setCustomValidity(""));
  document.addEventListener("revival-session-ready", () => {
    if (!panel.hidden && !busy && !state && login.hidden) request();
  });
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view === "accounts" && detail.administrator) request();
    else {
      ++generation;
      busy = false;
      state = samba = operation = opener = null;
      if (dialog.open) dialog.close();
      editor.reset();
      members.replaceChildren();
      title.textContent = description.textContent = message.textContent = "";
      login.hidden = true;
      render();
    }
  });
})();
